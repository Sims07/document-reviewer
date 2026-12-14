"""Local Confluence links. The system browser owns rendering and authentication."""

from collections.abc import Callable
from uuid import UUID

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ..design_system import (
    CompactToolbar,
    ReviewFeedback,
    ToolbarGlyph,
    dashboard_hint,
    primary_button,
    status,
)
from .adr_tabs_ui import VersionAdrTabs
from .api import VersionAdr
from .navigation import stable_reference
from .ports import ReferenceCatalog, ReferenceStorageError, VersionAdrCatalog
from .source_access_ui import https_url


class ExternalConfluencePanel(QWidget):
    """Offer explicit open and edit actions without starting a web view."""

    def __init__(
        self,
        catalog: ReferenceCatalog,
        adr_catalog: VersionAdrCatalog,
        toggle_maximize: Callable[[], None],
        open_url: Callable[[QUrl], bool] = QDesktopServices.openUrl,
    ) -> None:
        super().__init__()
        self.setProperty("reviewPane", True)
        self.catalog = catalog
        self.open_url = open_url
        self.item_id: UUID | None = None
        self.reference: str | None = None
        self.selected_adr: VersionAdr | None = None
        self.toolbar = CompactToolbar("Confluence", "Actions Confluence", review=True)
        self.open_action = self.toolbar.command("Ouvrir dans le navigateur", self.open_selected)
        self.associate = self.toolbar.command(
            "Associer la page du DAL…", self.edit_reference, glyph=ToolbarGlyph.ADDRESS
        )
        self.remove = self.toolbar.command("Retirer la page du DAL…", self.remove_reference)
        self.maximize_action = self.toolbar.command(
            "Maximiser le panneau", toggle_maximize, glyph=ToolbarGlyph.EXPAND
        )
        self.adr_tabs = VersionAdrTabs(adr_catalog, self.select_adr, lambda: "")
        self.open_button = primary_button("Ouvrir dans le navigateur")
        self.open_button.clicked.connect(self.open_action.trigger)
        self.open_action.changed.connect(
            lambda: self.open_button.setEnabled(self.open_action.isEnabled())
        )
        self.message = ReviewFeedback("")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.toolbar)
        layout.addWidget(dashboard_hint("Les liens s’ouvrent dans le navigateur du poste."))
        layout.addWidget(self.adr_tabs)
        layout.addWidget(self.open_button)
        layout.addWidget(self.message)
        layout.addStretch(1)
        self.select_adr(None)

    def select_version_item(self, item_id: UUID, url: str | None, version_id: UUID | None) -> None:
        self.item_id = item_id
        self.reference = url
        self.select_adr(None)
        self.adr_tabs.set_version(version_id, has_dal_reference=url is not None)

    def clear_item(self) -> None:
        self.item_id = None
        self.reference = None
        self.adr_tabs.set_version(None)
        self.select_adr(None)

    def select_adr(self, entry: VersionAdr | None) -> None:
        self.selected_adr = entry
        self.open_action.setEnabled(self.item_id is not None and bool(entry or self.reference))
        self.associate.setEnabled(self.item_id is not None)
        self.associate.setText(
            "Modifier le lien de la page du DAL…" if self.reference else "Associer la page du DAL…"
        )
        self.remove.setEnabled(self.item_id is not None and self.reference is not None)
        if entry:
            status(self.message, "ADR sélectionné · Ouvrir dans le navigateur.")
        elif self.reference:
            status(self.message, "Page du DAL associée.")
        elif self.item_id is not None:
            status(self.message, "Aucune page Confluence associée à ce DAL.")
        else:
            status(self.message, "")

    def open_selected(self) -> None:
        value = self.selected_adr.url if self.selected_adr else self.reference
        if self.item_id is None or value is None:
            return
        try:
            url = https_url(stable_reference(value, confirmed=True))
        except ValueError:
            status(self.message, "Ce lien n’est pas une adresse Confluence HTTPS valide.", "error")
            return
        if not self.open_url(url):
            status(self.message, "Impossible d’ouvrir le navigateur par défaut.", "error")
        else:
            status(self.message, "Lien transmis au navigateur.")

    def edit_reference(self) -> None:
        item, previous = self.item_id, self.reference
        if item is None:
            return
        raw, accepted = QInputDialog.getText(
            self,
            "Page Confluence du DAL",
            "Adresse HTTPS de la page du DAL :",
            QLineEdit.EchoMode.Normal,
            previous or "",
        )
        if not accepted or (self.item_id, self.reference) != (item, previous):
            return
        try:
            url = https_url(raw.strip())
            value = bytes(url.toEncoded().data()).decode("ascii")
            stable_reference(value, confirmed=True)
            confirmed = False
            try:
                stable_reference(value)
            except ValueError:
                yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
                confirmed = (
                    QMessageBox.question(
                        self,
                        "Enregistrer cette adresse ?",
                        "L’adresse contient des paramètres potentiellement sensibles. "
                        "Elle sera enregistrée uniquement sur ce poste.",
                        yes | no,
                        no,
                    )
                    == yes
                )
                if not confirmed or (self.item_id, self.reference) != (item, previous):
                    return
            self.catalog.save_reference(
                "confluence", item, value, "Confluence", confirmed=confirmed
            )
        except ValueError as error:
            status(self.message, str(error), "error")
        except ReferenceStorageError:
            status(self.message, "Impossible d’enregistrer le lien. Réessayez.", "error")
        else:
            self.reference = value
            self.adr_tabs.tabs.setCurrentIndex(0)
            self.select_adr(None)
            status(self.message, "Page du DAL enregistrée.", "success")

    def remove_reference(self) -> None:
        item, previous = self.item_id, self.reference
        if item is None or not previous:
            return
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        if QMessageBox.question(
            self,
            "Retirer la page du DAL",
            "Retirer le lien local ? La page ne sera pas modifiée.",
            yes | no,
            no,
        ) != yes or (self.item_id, self.reference) != (item, previous):
            return
        try:
            self.catalog.remove_reference("confluence", item)
        except ReferenceStorageError:
            status(self.message, "Impossible de retirer le lien.", "error")
        else:
            self.reference = None
            self.select_adr(self.selected_adr)
