from collections.abc import Callable
from uuid import UUID

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEnginePage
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
    QVBoxLayout,
    QWidget,
)

from ..design_system import (
    CompactToolbar,
    ReviewFeedback,
    ToolbarGlyph,
    VisualState,
    dashboard_hint,
    heading,
    primary_button,
    status,
)
from .adr_tabs_ui import VersionAdrTabs
from .api import VersionAdr
from .browser import SourcePage
from .navigation import origin, origin_address, requires_reference_confirmation, stable_reference
from .ports import ReferenceCatalog, ReferenceStorageError, SourceCredentialStore, VersionAdrCatalog
from .source_access_ui import SourceAccessDialog, https_url
from .source_login_ui import SourceLoginControls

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
        saved_access: tuple[tuple[str, int] | None, set[tuple[str, int]]],
        save_origins: Callable[[set[tuple[str, int]], tuple[str, int] | None], None],
        save_zoom: Callable[[int], None],
        toggle_maximize: Callable[[], None],
        *,
        credential_store: SourceCredentialStore | None = None,
        adr_catalog: VersionAdrCatalog | None = None,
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
        self._dal_reference: str | None = None
        self._version_adr = False
        self.business_origins: set[tuple[str, int]] = set()
        self.primary_origin, self.extra_origins = saved_access
        self.save_zoom = save_zoom
        self.blocked_sites: set[str] = set()
        self._apply_origins()
        self.pending_restore: QUrl | None = None
        self.restore_error: str | None = None
        self.page_ready = False
        self.blocked = False
        self.saving = False
        self.renderer_failed = False

        self.setProperty("reviewPane", True)
        self.toolbar = CompactToolbar(name, f"Autres actions {name}", review=True)
        self.toolbar.command(
            "Afficher ou modifier l’adresse", self.address_dialog_open, glyph=ToolbarGlyph.ADDRESS
        )
        self.associate = self.toolbar.command(
            "Associer cette page au DAL", self.associate_current_page, glyph=ToolbarGlyph.BOOKMARK
        )
        self.reload_action = self.toolbar.command(
            "Actualiser la page", self.reload, glyph=ToolbarGlyph.RELOAD
        )
        self.maximize_action = self.toolbar.command(
            "Maximiser le panneau", toggle_maximize, glyph=ToolbarGlyph.EXPAND
        )
        self.back = self.toolbar.command("Page précédente", view.back)
        self.forward = self.toolbar.command("Page suivante", view.forward)
        self.toolbar.command("Réduire le zoom", lambda: self.zoom(-0.1))
        self.toolbar.command("Agrandir le zoom", lambda: self.zoom(0.1))
        self.toolbar.command("Réinitialiser le zoom", lambda: self.set_zoom(100))
        self.toolbar.command("Copier l’adresse courante", self.copy_address)
        self.return_to_reference = self.toolbar.command(
            "Revenir à la page associée", self.retry_restore
        )
        self.remove_association = self.toolbar.command(
            "Supprimer l’association", self.delete_association
        )
        self.toolbar.command("Paramètres avancés · Accès au référentiel…", self.edit_access)
        self.login_controls = (
            SourceLoginControls(
                self,
                self._ready_login_page,
                credential_store,
                self._confirm_login_saved,
            )
            if kind == "confluence" and credential_store is not None
            else None
        )
        if self.login_controls is not None:
            login = self.login_controls
            self.toolbar.command("Mémoriser la connexion Confluence…", login.remember)
            self.toolbar.command(
                "Préremplir la connexion Confluence", lambda: login.fill(interactive=True)
            )
            self.toolbar.command("Connexion automatique Confluence…", login.configure_auto_submit)
            self.toolbar.command("Oublier la connexion Confluence…", login.forget)
        self.review_blocked = self.toolbar.command(
            "Examiner un site bloqué…", self.review_blocked_site
        )
        self.review_blocked.setVisible(False)

        self.adr_tabs = (
            VersionAdrTabs(adr_catalog, self._view_version_adr, self._adr_address_hint)
            if kind == "confluence" and adr_catalog is not None
            else None
        )
        self.message = ReviewFeedback(
            "Aucun DAL sélectionné.", quiet=frozenset({"Associé", "Non associé"})
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        layout.addWidget(self.toolbar)
        if self.adr_tabs is not None:
            layout.addWidget(self.adr_tabs)
        layout.addWidget(self.message)
        self.empty_state = QWidget()
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.addStretch(1)
        empty_layout.addWidget(
            heading("Aucune référence associée"), alignment=Qt.AlignmentFlag.AlignHCenter
        )
        help_text = QLabel(f"Retrouvez la page {name} correspondant au DAL, puis associez-la.")
        help_text.setWordWrap(True)
        help_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(help_text)
        self.open_source = primary_button(f"Ouvrir {name}…")
        self.open_source.clicked.connect(self.address_dialog_open)
        empty_layout.addWidget(self.open_source, alignment=Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addStretch(1)
        self.empty_state.hide()
        layout.addWidget(self.empty_state, 1)
        layout.addWidget(view, 1)
        self.address_dialog = QDialog(self)
        self.address_dialog.setWindowTitle(f"Adresse · {name}")
        self.address_dialog.resize(560, 120)
        self.address = QLineEdit()
        self.address.setAccessibleName(f"Adresse HTTPS {name}")
        self.address.setProperty("dashboardControl", True)
        self.address.setPlaceholderText("Adresse HTTPS de la page")
        address_buttons = QHBoxLayout()
        go = primary_button("Ouvrir la page")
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
        address_layout.setContentsMargins(16, 14, 16, 14)
        address_layout.setSpacing(8)
        address_layout.addWidget(heading(f"Adresse de {name}"))
        address_layout.addWidget(
            dashboard_hint("Ouvrir une page HTTPS sans remplacer le lien du DAL.")
        )
        address_layout.addWidget(self.address)
        address_layout.addWidget(self.address_error)
        address_layout.addLayout(address_buttons)
        go.clicked.connect(self.open_address)
        copy.clicked.connect(self.copy_address)
        close.clicked.connect(self.address_dialog.reject)

        page.policy.origin_blocked.connect(
            self.report_blocked_site, Qt.ConnectionType.QueuedConnection
        )
        self._connect_page(page)
        self._update_actions()

    def _confirm_login_saved(self) -> None:
        status(self.message, "Connexion Confluence mémorisée dans le coffre Windows.", "success")

    def _ready_login_page(self) -> SourcePage | None:
        return (
            self.page if self.isVisible() and self.page_ready and not self.renderer_failed else None
        )

    def _connect_page(self, page: SourcePage) -> None:
        page.urlChanged.connect(lambda url: self._url_changed(page, url))
        page.loadingChanged.connect(lambda info: self.loading_changed(page, info))
        page.blocked.connect(lambda: self.navigation_blocked(page))
        page.renderProcessTerminated.connect(
            lambda reason, code: self.renderer_terminated(page, reason, code)
        )
        page.origin_blocked.connect(
            lambda address: self.report_blocked_site(address) if page is self.page else None
        )

    def renderer_terminated(
        self, page: SourcePage, reason: QWebEnginePage.RenderProcessTerminationStatus, code: int
    ) -> None:
        if page is not self.page:
            return
        self.renderer_failed = True
        self.page_ready = False
        self.pending_restore = None
        self._show_association()

    def reload(self) -> None:
        if not self.renderer_failed:
            self.view.reload()
            return
        if self.reference is not None:
            self.retry_restore()
        else:
            self._reset_page()
            self._clear_blocked_sites()
            self._show_association()
            self.address_dialog_open()

    def _reset_page(self) -> None:
        # Keep the source profile (including SSO session), isolate the document's
        # history and reject callbacks still queued for the retired page.
        retired = self.page
        self.page = retired.fresh_page(self.view)
        self.page_ready = False
        self.renderer_failed = False
        self.blocked = False
        self.pending_restore = None
        self.restore_error = None
        self.view.stop()
        zoom = self.view.zoomFactor()
        self.view.setPage(self.page)
        self.view.setZoomFactor(zoom)
        retired.deleteLater()
        self._connect_page(self.page)
        self.address.clear()

    def _update_actions(self) -> None:
        self.back.setEnabled(not self.renderer_failed and self.view.history().canGoBack())
        self.forward.setEnabled(not self.renderer_failed and self.view.history().canGoForward())
        self.reload_action.setText(
            "Recharger le référentiel" if self.renderer_failed else "Actualiser la page"
        )
        current = self.page.url()
        matches = self.reference is not None and current == QUrl(self.reference)
        self.associate.setText(
            "Remplacer la référence par cette page"
            if self.reference
            else "Associer cette page au DAL"
        )
        self.associate.setEnabled(
            not self._version_adr
            and self.item_id is not None
            and self.page_ready
            and not matches
            and not self.saving
        )
        self.return_to_reference.setEnabled(self.reference is not None and not self.saving)
        self.remove_association.setEnabled(
            not self._version_adr and self.reference is not None and not self.saving
        )
        association = "Référence enregistrée" if self.reference else "Aucune référence associée"
        self.toolbar.set_badge(
            ("Associée" if self.reference else "À associer") if self.item_id is not None else "",
            VisualState.SUCCESS if self.reference else VisualState.PENDING,
        )
        self.toolbar.title.setAccessibleName(f"{self.source_name} · {association}")
        self.toolbar.title.setToolTip(association)

    def _show_association(self) -> None:
        self._update_actions()
        url = self.page.url()
        empty = (
            self.item_id is not None
            and self.reference is None
            and (url.isEmpty() or url == _BLANK)
            and not self.blocked_sites
            and not self.blocked
            and not self.renderer_failed
            and self.restore_error is None
        )
        self.empty_state.setVisible(empty)
        self.view.setVisible(not empty)
        if self.renderer_failed:
            status(self.message, "Rendu interrompu · Recharger le référentiel (↻).", "error")
        elif self.blocked_sites:
            status(self.message, "Site bloqué · Menu ⋯ pour examiner l’adresse.", "error")
        elif self.item_id is None:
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
        if not self.address_dialog.isVisible():
            self.address.setText("" if url == _BLANK else url.toDisplayString())
        self._show_association()

    def _apply_origins(self) -> None:
        principal = {self.primary_origin} if self.primary_origin is not None else set()
        self.page.policy.replace(self.business_origins | principal | self.extra_origins)

    def _update_access(self, primary: str, additional: set[str]) -> bool:
        main = origin(primary) if primary else None
        extras = {origin(site) for site in additional}
        try:
            self.save_origins(extras, main)
        except ReferenceStorageError:
            return False
        self.primary_origin = main
        self.extra_origins = extras
        self._apply_origins()
        self.blocked_sites.difference_update(additional | {primary})
        self.review_blocked.setVisible(bool(self.blocked_sites))
        return True

    def edit_access(self) -> None:
        dialog = SourceAccessDialog(
            self.source_name,
            origin_address(self.primary_origin) if self.primary_origin else "",
            {origin_address(site) for site in self.extra_origins},
            self._update_access,
            self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            status(
                self.message, "Autorisations enregistrées. Actualisez pour réessayer.", "success"
            )

    def address_dialog_open(self) -> None:
        current = self.page.url()
        if current.scheme() == "https":
            self.address.setText(_encoded(current))
        elif not self.address.text() and self.primary_origin:
            self.address.setText(origin_address(self.primary_origin))
        self.address_error.clear()
        self.address.selectAll()
        self.address.setFocus()
        self.address_dialog.exec()

    def copy_address(self) -> None:
        current = self.page.url()
        if current.scheme() == "https":
            QApplication.clipboard().setText(_encoded(current))

    def open_address(self) -> None:
        value = self.address.text().strip()
        try:
            url = https_url(value)
            candidate = origin(value)
        except ValueError:
            message = "Saisissez une adresse HTTPS valide, sans identifiants."
            status(self.address_error, message, "error")
            status(self.message, message, "error")
            return
        if not self.page.policy.permits(url) and not self._confirm(
            "Ouvrir un autre site",
            f"Autoriser ce site pour la consultation en cours ?\n\n{origin_address(candidate)}",
            "Autoriser et ouvrir",
        ):
            return
        if self.pending_restore is not None or self.renderer_failed:
            self._reset_page()
        self.business_origins.add(candidate)
        self._apply_origins()
        self._clear_blocked_sites()
        self.restore_error = None
        self.address_dialog.accept()
        self.empty_state.hide()
        self.view.show()
        self.page.setUrl(url)

    def zoom(self, delta: float) -> None:
        self.set_zoom(round((self.view.zoomFactor() + delta) * 100))

    def set_zoom(self, percent: int, *, persist: bool = True) -> None:
        bounded = min(250, max(50, percent))
        self.view.setZoomFactor(bounded / 100)
        if persist:
            self.save_zoom(bounded)
            status(self.message, f"Zoom {bounded} %", "success")

    def report_blocked_site(self, address: str) -> None:
        if (
            address in self.blocked_sites
            or self.page.policy.permits(QUrl(address))
            or len(self.blocked_sites) >= 32
        ):
            return
        self.blocked_sites.add(address)
        self.review_blocked.setVisible(True)
        self._show_association()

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
            "Autorisez ce site seulement si vous le connaissez et si son accès est nécessaire."
            f"\n\n{address}",
            _YES | _NO,
            _NO,
        )
        if answer == _YES:
            primary = origin_address(self.primary_origin) if self.primary_origin else ""
            extras = {origin_address(site) for site in self.extra_origins}
            if self._update_access(primary, extras | {address}):
                status(self.message, "Site autorisé. Actualisez pour réessayer.", "success")
            else:
                status(self.message, "Impossible d’enregistrer l’autorisation.", "error")

    def _clear_blocked_sites(self) -> None:
        self.blocked_sites.clear()
        self.review_blocked.setVisible(False)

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

    def _adr_address_hint(self) -> str:
        # Never suggest a login page or its query string in the association form.
        if self.page_ready:
            try:
                return stable_reference(_encoded(self.page.url()))
            except ValueError:
                pass
        return ""

    def select_version_item(self, item_id: UUID, url: str | None, version_id: UUID | None) -> None:
        if self.adr_tabs is None or version_id is None:
            if self.adr_tabs is not None:
                self.adr_tabs.set_version(None)
            self.select_item(item_id, url)
            return
        self.item_id = item_id
        self._dal_reference = url
        self.adr_tabs.set_version(version_id, has_dal_reference=url is not None)

    def _view_version_adr(self, entry: VersionAdr | None) -> None:
        if self.item_id is not None:
            self.select_item(
                self.item_id,
                entry.url if entry else self._dal_reference,
                version_adr=entry is not None,
            )

    def select_item(self, item_id: UUID, url: str | None, *, version_adr: bool = False) -> None:
        self._version_adr = version_adr
        self.item_id = item_id
        self.reference = url
        self._reset_page()
        self.business_origins.clear()
        self._apply_origins()
        self._clear_blocked_sites()
        if url is not None:
            self._restore()
        else:
            self.page.setUrl(_BLANK)
            self._show_association()

    def clear_item(self) -> None:
        self.item_id = None
        self._version_adr = False
        self._dal_reference = None
        if self.adr_tabs is not None:
            self.adr_tabs.set_version(None)
        self.reference = None
        self._reset_page()
        self.business_origins.clear()
        self._apply_origins()
        self._clear_blocked_sites()
        self.page.setUrl(_BLANK)
        self._show_association()

    def retry_restore(self) -> None:
        if self.reference is not None:
            self._reset_page()
            self._clear_blocked_sites()
            self._restore()

    def _restore(self) -> None:
        if self.reference is None:
            return
        try:
            value = stable_reference(self.reference, confirmed=True)
            url = https_url(value)
            self.business_origins.add(origin(_encoded(url)))
            self._apply_origins()
        except ValueError:
            self.restore_error = "Vérifiez les adresses autorisées ou remplacez la référence."
            self._show_association()
            return
        self.pending_restore = url
        self.restore_error = None
        self.address.setText(value)
        self._show_association()
        self.page.setUrl(url)

    def _confirm(self, title: str, message: str, action: str) -> bool:
        parent = self.address_dialog if self.address_dialog.isVisible() else self
        dialog = QMessageBox(QMessageBox.Icon.Question, title, message, parent=parent)
        accept = dialog.addButton(action, QMessageBox.ButtonRole.AcceptRole)
        cancel = dialog.addButton(QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is accept

    def associate_current_page(self) -> None:
        item_id, page, previous = self.item_id, self.page, self.reference
        if self._version_adr or item_id is None or not self.page_ready or self.saving:
            return
        value = _encoded(page.url())
        try:
            principal = {self.primary_origin} if self.primary_origin is not None else set()
            sensitive = requires_reference_confirmation(value, self.business_origins | principal)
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
            self._dal_reference = value
            self.pending_restore = None
            self.restore_error = None
            self._show_association()
        finally:
            self.saving = False
            self._update_actions()

    def delete_association(self) -> None:
        item_id, page, previous = self.item_id, self.page, self.reference
        if self._version_adr or item_id is None or previous is None:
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
        self._dal_reference = None
        self.pending_restore = None
        self.restore_error = None
        self._show_association()

    def loading_changed(self, page: SourcePage, info: QWebEngineLoadingInfo) -> None:
        if page is not self.page or self.renderer_failed or info.url() == _BLANK:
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
            if self.login_controls is not None:
                self.login_controls.reference_restored()
        if self.reference is None and not self.page_ready and not self.blocked:
            self._update_actions()
            status(self.message, "Non associé · chargement impossible. Réessayez.", "error")
        else:
            self._show_association()
        if self.page_ready and self.login_controls is not None:
            self.login_controls.fill()
