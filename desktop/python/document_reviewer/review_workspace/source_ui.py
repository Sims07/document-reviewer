from collections.abc import Callable
from uuid import UUID

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..design_system import heading, status
from .browser import SourcePage
from .navigation import origin, requires_reference_confirmation, stable_reference
from .ports import ReferenceCatalog, ReferenceStorageError

_BLANK = QUrl("about:blank")
_YES = QMessageBox.StandardButton.Yes
_NO = QMessageBox.StandardButton.No


def _encoded(url: QUrl) -> str:
    return bytes(url.toEncoded().data()).decode("ascii")


class SourcePanel(QWidget):
    def __init__(
        self,
        name: str,
        kind: str,
        view: QWebEngineView,
        page: SourcePage,
        catalog: ReferenceCatalog,
        saved_origins: set[tuple[str, int]],
        save_origins: Callable[[set[tuple[str, int]]], None],
    ) -> None:
        super().__init__()
        self.source_name = name
        self.view = view
        self.page = page
        self.kind = kind
        self.catalog = catalog
        self.save_origins = save_origins
        self.item_id: UUID | None = None
        self.reference: str | None = None
        self.business_origins: set[tuple[str, int]] = set()
        self.extra_origins = saved_origins
        self.pending_restore: QUrl | None = None
        self.restore_error: str | None = None
        self.page_ready = False
        self.blocked = False
        self.saving = False

        self.address = QLineEdit()
        self.address.setAccessibleName(f"Adresse HTTPS {name}")
        self.address.setPlaceholderText("Adresse HTTPS du référentiel")
        self.extra = QLineEdit()
        self.extra.setAccessibleName(f"Origines de connexion et de ressources {name}")
        self.extra.setPlaceholderText("Adresses HTTPS de connexion et de ressources autorisées")
        self.extra.setText(
            " ".join(
                f"https://{f'[{host}]' if ':' in host else host}:{port}"
                for host, port in sorted(saved_origins)
            )
        )
        self.message = QLabel("Aucun DAL sélectionné.")
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)

        layout = QVBoxLayout(self)
        layout.addWidget(heading(name))
        layout.addWidget(self.extra)
        address_bar = QHBoxLayout()
        go = QPushButton("Ouvrir")
        address_bar.addWidget(self.address, 1)
        address_bar.addWidget(go)
        layout.addLayout(address_bar)

        bar = QHBoxLayout()
        self.back = QPushButton("Précédent")
        self.forward = QPushButton("Suivant")
        reload = QPushButton("Actualiser")
        smaller = QPushButton("−")
        larger = QPushButton("+")
        smaller.setAccessibleName(f"Réduire le zoom {name}")
        larger.setAccessibleName(f"Agrandir le zoom {name}")
        for button in (self.back, self.forward, reload, smaller, larger):
            bar.addWidget(button)
        bar.addStretch()
        reference_button = QToolButton()
        reference_button.setText("Référence")
        reference_button.setAccessibleName(f"Actions de référence {name}")
        menu = QMenu(reference_button)
        self.associate = menu.addAction("Associer cette page au DAL")
        self.return_to_reference = menu.addAction("Revenir à la page associée")
        self.remove_association = menu.addAction("Supprimer l’association")
        reference_button.setMenu(menu)
        reference_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        bar.addWidget(reference_button)
        layout.addLayout(bar)
        layout.addWidget(self.message)
        layout.addWidget(view, 1)

        self.back.clicked.connect(view.back)
        self.forward.clicked.connect(view.forward)
        reload.clicked.connect(view.reload)
        smaller.clicked.connect(lambda: self.zoom(-0.1))
        larger.clicked.connect(lambda: self.zoom(0.1))
        go.clicked.connect(self.open_address)
        self.address.returnPressed.connect(self.open_address)
        self.associate.triggered.connect(self.associate_current_page)
        self.remove_association.triggered.connect(self.delete_association)
        self.return_to_reference.triggered.connect(self.retry_restore)
        self._connect_page(page)
        self._update_actions()

    def _connect_page(self, page: SourcePage) -> None:
        page.urlChanged.connect(lambda url: self._url_changed(page, url))
        page.loadingChanged.connect(lambda info: self.loading_changed(page, info))
        page.blocked.connect(lambda: self.navigation_blocked(page))

    def _reset_page(self) -> None:
        # Keep the source profile (including SSO session), isolate the document's
        # history and reject callbacks still queued for the retired page.
        retired = self.page
        self.page = retired.fresh_page(self.view)
        self.page_ready = False
        self.blocked = False
        self.pending_restore = None
        self.restore_error = None
        self.view.stop()
        self.view.setPage(self.page)
        retired.deleteLater()
        self._connect_page(self.page)
        self.address.clear()

    def _update_actions(self) -> None:
        self.back.setEnabled(self.view.history().canGoBack())
        self.forward.setEnabled(self.view.history().canGoForward())
        current = self.page.url()
        matches = self.reference is not None and current == QUrl(self.reference)
        self.associate.setText(
            "Remplacer la référence par cette page"
            if self.reference
            else "Associer cette page au DAL"
        )
        self.associate.setEnabled(
            self.item_id is not None and self.page_ready and not matches and not self.saving
        )
        self.return_to_reference.setEnabled(self.reference is not None and not self.saving)
        self.remove_association.setEnabled(self.reference is not None and not self.saving)

    def _show_association(self) -> None:
        self._update_actions()
        if self.item_id is None:
            status(self.message, "Aucun DAL sélectionné.")
        elif self.pending_restore is not None:
            status(self.message, "Restauration en cours…")
        elif self.restore_error:
            status(self.message, f"Restauration impossible. {self.restore_error}", "error")
        elif self.reference is None:
            status(self.message, "Non associé")
        elif self.page_ready and self.page.url() == QUrl(self.reference):
            status(self.message, "Associé", "success")
        else:
            status(self.message, "Page différente · référence enregistrée")

    def _url_changed(self, page: SourcePage, url: QUrl) -> None:
        if page is not self.page:
            return
        self.address.setText("" if url == _BLANK else url.toDisplayString())
        self._show_association()

    def _apply_origins(self, primary: tuple[str, int], *, save: bool) -> None:
        if save:
            extras = {
                origin(_encoded(QUrl(text, QUrl.ParsingMode.StrictMode)))
                for text in self.extra.text().split()
            }
            if extras != self.extra_origins:
                self.save_origins(extras)
                self.extra_origins = extras
        self.business_origins.add(primary)
        self.page.policy.replace(self.business_origins | self.extra_origins)

    def open_address(self) -> None:
        url = QUrl(self.address.text().strip(), QUrl.ParsingMode.StrictMode)
        try:
            self._apply_origins(origin(_encoded(url)), save=True)
        except ValueError:
            status(self.message, "Vérifiez les adresses HTTPS autorisées.", "error")
            return
        except ReferenceStorageError:
            status(self.message, "Impossible d’enregistrer les origines. Réessayez.", "error")
            return
        if self.pending_restore is not None:
            self._reset_page()
        self.pending_restore = None
        self.restore_error = None
        self.page.setUrl(url)

    def zoom(self, delta: float) -> None:
        self.view.setZoomFactor(min(2.5, max(0.5, self.view.zoomFactor() + delta)))

    def navigation_blocked(self, page: SourcePage) -> None:
        if page is not self.page:
            return
        self.blocked = True
        message = "Vérifiez les origines autorisées, puis réessayez."
        if self.pending_restore is not None:
            self.pending_restore = None
            self.restore_error = message
            self._show_association()
        else:
            status(self.message, message, "error")

    def select_item(self, item_id: UUID, url: str | None) -> None:
        self.item_id = item_id
        self.reference = url
        self._reset_page()
        if url is not None:
            self._restore(save_origins=False)
        else:
            self.page.setUrl(_BLANK)
            self._show_association()

    def clear_item(self) -> None:
        self.item_id = None
        self.reference = None
        self._reset_page()
        self.page.setUrl(_BLANK)
        self._show_association()

    def retry_restore(self) -> None:
        self._restore(save_origins=True)

    def _restore(self, *, save_origins: bool) -> None:
        if self.reference is None:
            return
        try:
            value = stable_reference(self.reference, confirmed=True)
            url = QUrl(value, QUrl.ParsingMode.StrictMode)
            self._apply_origins(origin(_encoded(url)), save=save_origins)
        except ValueError:
            self.restore_error = "Vérifiez les adresses autorisées ou remplacez la référence."
            self._show_association()
            return
        except ReferenceStorageError:
            self.restore_error = "Impossible d’enregistrer les origines. Réessayez."
            self._show_association()
            return
        # A retry starts a fresh load, even if a previous request is still in flight.
        if save_origins:
            self._reset_page()
        self.pending_restore = url
        self.restore_error = None
        self.address.setText(value)
        self._show_association()
        self.page.setUrl(url)

    def _confirm(self, title: str, message: str, action: str) -> bool:
        dialog = QMessageBox(QMessageBox.Icon.Question, title, message, parent=self)
        accept = dialog.addButton(action, QMessageBox.ButtonRole.AcceptRole)
        cancel = dialog.addButton(QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is accept

    def associate_current_page(self) -> None:
        item_id, page, previous = self.item_id, self.page, self.reference
        if item_id is None or not self.page_ready or self.saving:
            return
        value = _encoded(page.url())
        try:
            sensitive = requires_reference_confirmation(value, self.business_origins)
        except ValueError as error:
            suffix = " · Référence conservée" if previous is not None else ""
            status(self.message, f"Association refusée. {error}{suffix}", "error")
            return
        if sensitive or previous is not None:
            action = "Remplacer la référence" if previous is not None else "Associer quand même"
            if sensitive:
                action = "Remplacer quand même" if previous is not None else action
                prompt = (
                    "Cette adresse contient des paramètres potentiellement sensibles. "
                    "Elle sera enregistrée uniquement sur ce poste et ne sera pas exportée."
                )
            else:
                prompt = "Remplacer la référence enregistrée par la page actuellement affichée ?"
            if not self._confirm(self.associate.text(), prompt, action):
                return
        if self.page is not page or self.item_id != item_id or self.reference != previous:
            return
        if not self.page_ready or _encoded(page.url()) != value:
            status(self.message, "La page a changé. Vérifiez son adresse puis réessayez.", "error")
            return
        self.saving = True
        self._update_actions()
        status(self.message, "Enregistrement en cours…")
        self.message.repaint()
        try:
            self.catalog.save_reference(
                self.kind, item_id, value, self.source_name, confirmed=sensitive
            )
        except (ReferenceStorageError, ValueError):
            suffix = " La référence précédente est conservée." if previous is not None else ""
            status(self.message, f"Erreur de sauvegarde. Réessayez.{suffix}", "error")
        else:
            self.reference = value
            self.pending_restore = None
            self.restore_error = None
            self._show_association()
        finally:
            self.saving = False
            self._update_actions()

    def delete_association(self) -> None:
        item_id, page, previous = self.item_id, self.page, self.reference
        if item_id is None or previous is None:
            return
        if (
            QMessageBox.question(
                self,
                "Supprimer l’association",
                f"Supprimer la référence {self.source_name} de ce DAL ?",
                _YES | _NO,
                _NO,
            )
            != _YES
        ):
            return
        if self.page is not page or self.item_id != item_id or self.reference != previous:
            return
        try:
            self.catalog.remove_reference(self.kind, item_id)
        except ReferenceStorageError:
            status(self.message, "Suppression impossible. La référence est conservée.", "error")
            return
        self.reference = None
        self.pending_restore = None
        self.restore_error = None
        self._show_association()

    def loading_changed(self, page: SourcePage, info: QWebEngineLoadingInfo) -> None:
        if page is not self.page or info.url() == _BLANK:
            return
        state = info.status()
        load = QWebEngineLoadingInfo.LoadStatus
        domain = QWebEngineLoadingInfo.ErrorDomain
        if state == load.LoadStartedStatus:
            self.blocked = False
            self.page_ready = False
            self._show_association()
            return
        target = self.pending_restore
        self.pending_restore = None
        code = info.errorCode() if info.errorDomain() == domain.HttpStatusCodeDomain else 0
        self.page_ready = (
            state == load.LoadSucceededStatus and not info.isErrorPage() and code < 400
        )
        if target is not None and (not self.page_ready or page.url() != target):
            if self.page_ready or code in (401, 403):
                reason = "Vérifiez l’accès à la page et, si nécessaire, reconnectez-vous."
            elif info.errorDomain() == domain.CertificateErrorDomain:
                reason = "Le certificat a été refusé. Vérifiez l’accès puis réessayez."
            elif info.errorDomain() in (domain.ConnectionErrorDomain, domain.DnsErrorDomain):
                reason = "Vérifiez la connexion réseau, puis réessayez."
            else:
                reason = "La page est inaccessible. Vérifiez l’accès puis réessayez."
            self.restore_error = reason
        elif self.page_ready and self.reference is not None and page.url() == QUrl(self.reference):
            self.restore_error = None
        if self.reference is None and not self.page_ready and not self.blocked:
            self._update_actions()
            status(self.message, "Non associé · chargement impossible. Réessayez.", "error")
        else:
            self._show_association()
