from collections.abc import Callable
from uuid import UUID

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..design_system import CompactToolbar, status
from .navigation import origin, origin_address, stable_reference
from .source_access_ui import SourceAccessDialog, https_url, site_address


class SourcePanel(QWidget):
    def __init__(
        self,
        name: str,
        kind: str,
        view: QWebEngineView,
        configure: Callable[[set[tuple[str, int]]], None],
        save_reference: Callable[[str, UUID, str, str], None],
        remove_reference: Callable[[str, UUID], None],
        saved_access: str,
        save_access: Callable[[str], bool],
        save_zoom: Callable[[int], None],
        toggle_maximize: Callable[[], None],
    ) -> None:
        super().__init__()
        self.source_name = name
        self.view = view
        self.configure = configure
        self.kind = kind
        self.save_reference = save_reference
        self.remove_reference = remove_reference
        self.save_access = save_access
        self.save_zoom = save_zoom
        self.item_id: UUID | None = None
        self.associated = False
        self.blocked = False
        self.blocked_sites: set[str] = set()
        self.session_sites: set[tuple[str, int]] = set()
        primary, _, others = saved_access.partition("\n")
        self.primary = self._stored_site(primary)
        self.additional = {
            site for entry in others.splitlines() if (site := self._stored_site(entry))
        }
        self._apply_access()

        self.toolbar = CompactToolbar(name, f"Autres actions {name}")
        self.toolbar.command("Afficher ou modifier l’adresse", self.address_dialog_open, "URL")
        self.maximize_action = self.toolbar.command("Maximiser le panneau", toggle_maximize, "⤢")
        back = self.toolbar.command("Page précédente", view.back, "←")
        forward = self.toolbar.command("Page suivante", view.forward, "→")
        self.toolbar.command("Actualiser la page", view.reload, "↻")
        self.associate = self.toolbar.command(
            "Associer cette page au DAL", self.associate_current_page, "☆"
        )
        self.toolbar.command("Réduire le zoom", lambda: self.zoom(-0.1), "−")
        self.toolbar.command("Agrandir le zoom", lambda: self.zoom(0.1), "+")
        self.toolbar.command("Réinitialiser le zoom", lambda: self.set_zoom(100), "1:1")
        self.toolbar.command("Copier l’adresse courante", self.copy_address)
        self.remove_association = self.toolbar.command(
            "Supprimer l’association", self.delete_association
        )
        self.toolbar.command("Paramètres avancés · Accès au référentiel…", self.edit_access)
        self.review_blocked = self.toolbar.command(
            "Examiner un site bloqué…", self.review_blocked_site
        )
        self.review_blocked.setVisible(False)

        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.message.hide()
        self.message_timer = QTimer(self)
        self.message_timer.setSingleShot(True)
        self.message_timer.timeout.connect(self.message.hide)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.message)
        layout.addWidget(view, 1)
        self._association_changed(False)

        self.address_dialog = QDialog(self)
        self.address_dialog.setWindowTitle(f"Adresse · {name}")
        self.address_dialog.resize(560, 120)
        self.address = QLineEdit()
        self.address.setAccessibleName(f"Adresse HTTPS {name}")
        self.address.setPlaceholderText("Adresse HTTPS de la page")
        address_buttons = QHBoxLayout()
        go = QPushButton("Ouvrir")
        go.setDefault(True)
        copy = QPushButton("Copier l’adresse courante")
        copy.setAutoDefault(False)
        close = QPushButton("Fermer")
        close.setAutoDefault(False)
        for button in (go, copy, close):
            address_buttons.addWidget(button)
        self.address_error = QLabel()
        self.address_error.setWordWrap(True)
        address_layout = QVBoxLayout(self.address_dialog)
        address_layout.addWidget(self.address)
        address_layout.addWidget(self.address_error)
        address_layout.addLayout(address_buttons)
        go.clicked.connect(self.open_address)
        copy.clicked.connect(self.copy_address)
        close.clicked.connect(self.address_dialog.reject)

        def update_history() -> None:
            back.setEnabled(view.history().canGoBack())
            forward.setEnabled(view.history().canGoForward())

        def update_address(url: QUrl) -> None:
            if not self.address_dialog.isVisible():
                self.address.setText(
                    "" if url.toString() == "about:blank" else url.toDisplayString()
                )
            update_history()

        update_history()
        view.urlChanged.connect(update_address)
        view.loadFinished.connect(update_history)
        view.page().loadingChanged.connect(self.loading_changed)

    @staticmethod
    def _stored_site(value: str) -> str:
        try:
            return site_address(value)
        except ValueError:
            return ""

    def _apply_access(self) -> None:
        sites = self.additional | ({self.primary} if self.primary else set())
        self.configure(self.session_sites | {origin(site) for site in sites})

    def _update_access(self, primary: str, additional: set[str]) -> bool:
        if not self.save_access("\n".join((primary, *sorted(additional)))):
            return False
        self.primary = primary
        self.additional = additional
        self._apply_access()
        self.blocked_sites.difference_update(additional | {primary})
        self.review_blocked.setVisible(bool(self.blocked_sites))
        return True

    def edit_access(self) -> None:
        dialog = SourceAccessDialog(
            self.source_name, self.primary, self.additional, self._update_access, self
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._notice(
                "Autorisations enregistrées. Actualisez la page pour réessayer.", "success"
            )

    def address_dialog_open(self) -> None:
        current = self.view.url()
        if current.scheme() == "https":
            self.address.setText(current.toDisplayString())
        elif not self.address.text() and self.primary:
            self.address.setText(self.primary)
        self.address_error.clear()
        self.address.selectAll()
        self.address.setFocus()
        self.address_dialog.exec()

    def copy_address(self) -> None:
        current = self.view.url()
        if current.scheme() == "https":
            QApplication.clipboard().setText(bytes(current.toEncoded().data()).decode("ascii"))

    def open_address(self) -> None:
        value = self.address.text().strip()
        try:
            url = https_url(value)
            candidate = origin(value)
        except ValueError:
            message = "Saisissez une adresse HTTPS valide, sans identifiants."
            status(self.address_error, message, "error")
            self._notice(message, "error")
            return
        site = origin_address(candidate)
        if candidate not in self.session_sites and site not in self.additional | {self.primary}:
            answer = QMessageBox.question(
                self.address_dialog if self.address_dialog.isVisible() else self,
                "Ouvrir un autre site",
                f"Autoriser ce site pour la consultation en cours ?\n\n{site}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer is not QMessageBox.StandardButton.Yes:
                return
            self.session_sites.add(candidate)
            self._apply_access()
        self._clear_blocked()
        self.address_dialog.accept()
        self.view.setUrl(url)

    def zoom(self, delta: float) -> None:
        self.set_zoom(round((self.view.zoomFactor() + delta) * 100))

    def set_zoom(self, percent: int, *, persist: bool = True) -> None:
        bounded = min(250, max(50, percent))
        self.view.setZoomFactor(bounded / 100)
        if persist:
            self.save_zoom(bounded)
            self._notice(f"Zoom {bounded} %", "success")

    def _notice(self, text: str, state: str = "", *, temporary: bool = True) -> None:
        self.message_timer.stop()
        status(self.message, text, state)
        self.message.setToolTip(text)
        self.message.show()
        if temporary:
            self.message_timer.start(3500)

    def navigation_blocked(self) -> None:
        self.blocked = True
        self._notice("Ouverture bloquée par les règles de navigation.", "error", temporary=False)

    def report_blocked_site(self, address: str) -> None:
        if (
            address in self.blocked_sites
            or address in self.additional
            or address == self.primary
            or origin(address) in self.session_sites
            or len(self.blocked_sites) >= 32
        ):
            return
        self.blocked_sites.add(address)
        self.review_blocked.setVisible(True)
        self._notice("Site bloqué · Menu ⋯ pour examiner l’adresse.", "error", temporary=False)

    def review_blocked_site(self) -> None:
        if not self.blocked_sites:
            return
        address = min(self.blocked_sites)
        if len(self.blocked_sites) > 1:
            address, ok = QInputDialog.getItem(
                self,
                "Sites bloqués",
                "Site à examiner",
                sorted(self.blocked_sites),
                editable=False,
            )
            if not ok:
                return
        answer = QMessageBox.question(
            self,
            f"Autoriser un site pour {self.source_name} ?",
            f"Un site demandé par ce référentiel a été bloqué. Autorisez-le seulement si "
            f"vous connaissez ce site et si son accès est nécessaire.\n\n{address}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer is QMessageBox.StandardButton.Yes:
            if self._update_access(self.primary, self.additional | {address}):
                self._notice("Site autorisé. Actualisez la page pour réessayer.", "success")
            else:
                self._notice("Impossible d’enregistrer l’autorisation.", "error", temporary=False)

    def _clear_blocked(self) -> None:
        self.blocked = False
        self.blocked_sites.clear()
        self.review_blocked.setVisible(False)
        self.message_timer.stop()
        self.message.hide()

    def _association_changed(self, associated: bool) -> None:
        self.associated = associated
        self.associate.setEnabled(self.item_id is not None)
        self.remove_association.setEnabled(associated)
        association = "Référence associée au DAL" if associated else "Aucune référence associée"
        title = f"{self.source_name} ✓" if associated else self.source_name
        self.toolbar.title.setText(title)
        self.toolbar.title.setAccessibleName(f"{self.source_name} · {association}")
        self.toolbar.title.setToolTip(association)

    def select_item(self, item_id: UUID | None, url: str | None) -> None:
        self.item_id = item_id
        self.session_sites.clear()
        self._clear_blocked()
        self.view.history().clear()
        self._association_changed(bool(url))
        try:
            if url:
                stable = stable_reference(url)
                parsed = https_url(stable)
                self.session_sites.add(origin(stable))
                self._apply_access()
                self.address.setText(stable)
                self.view.setUrl(parsed)
                return
        except ValueError:
            self._notice("Référence invalide. Vérifiez son association.", "error", temporary=False)
        self._apply_access()
        self.view.setUrl(QUrl("about:blank"))
        self.address.clear()

    def clear_item(self) -> None:
        self.select_item(None, None)

    def associate_current_page(self) -> None:
        if self.item_id is None:
            self._notice("Sélectionnez un DAL avant d’associer une page.", "error")
            return
        try:
            value = stable_reference(self.view.url().toString())
        except ValueError as error:
            self._notice(str(error), "error")
            return
        question = QMessageBox.question(
            self,
            "Associer cette page au DAL",
            f"Enregistrer ce lien métier pour le DAL courant ?\n\n{value}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if question is not QMessageBox.StandardButton.Yes:
            return
        label = f"{self.view.url().host()}{self.view.url().path()}"[:200]
        self.save_reference(self.kind, self.item_id, value, label)
        self._association_changed(True)
        self._notice("Référence associée au DAL courant.", "success")

    def delete_association(self) -> None:
        if self.item_id is None:
            return
        answer = QMessageBox.question(
            self,
            "Supprimer l’association",
            f"Supprimer la référence {self.source_name} de ce DAL ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer is not QMessageBox.StandardButton.Yes:
            return
        self.remove_reference(self.kind, self.item_id)
        self.select_item(self.item_id, None)
        self._notice("Association supprimée.", "success")

    def loading_changed(self, info: QWebEngineLoadingInfo) -> None:
        if info.url().toString() == "about:blank":
            return
        state = info.status()
        if state == QWebEngineLoadingInfo.LoadStatus.LoadStartedStatus:
            self.blocked = False
            if not self.blocked_sites:
                self._notice("Chargement…", temporary=False)
        elif self.blocked_sites or self.blocked:
            return
        elif state == QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus:
            self._notice("Page chargée", "success")
        elif state == QWebEngineLoadingInfo.LoadStatus.LoadFailedStatus:
            self._notice(
                "Chargement impossible. Vérifiez l’accès puis actualisez.", "error", temporary=False
            )
        else:
            self._notice("Chargement interrompu")
