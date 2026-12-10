"""Named Confluence references belonging to the version currently being reviewed."""

from collections.abc import Callable
from html import escape
from uuid import UUID, uuid4

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from ..design_system import CompactToolbar, ReviewFeedback, ToolbarGlyph, dashboard_hint, status
from .api import VersionAdr
from .ports import ReferenceStorageError, VersionAdrCatalog
from .source_access_ui import https_url


class VersionAdrTabs(QWidget):
    def __init__(
        self,
        catalog: VersionAdrCatalog,
        show_reference: Callable[[VersionAdr | None], None],
        address_hint: Callable[[], str],
    ) -> None:
        super().__init__()
        self.catalog = catalog
        self.show_reference = show_reference
        self.address_hint = address_hint
        self.version_id: UUID | None = None
        self.entries: tuple[VersionAdr, ...] = ()
        self.active_id: UUID | None = None
        self.toolbar = CompactToolbar("ADR de la version", "Gérer les ADR", review=True)
        self.add = self.toolbar.command(
            "Associer un ADR…", self.add_entry, "Associer un ADR", glyph=ToolbarGlyph.ADDRESS
        )
        self.edit = self.toolbar.command("Modifier cet ADR…", self.edit_entry)
        self.remove = self.toolbar.command("Retirer cet ADR de la version…", self.remove_entry)
        self.tabs = QTabBar()
        self.tabs.setAccessibleName("Pages Confluence de la version")
        self.tabs.setExpanding(False)
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self._select)
        self.feedback = ReviewFeedback("")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.tabs)
        layout.addWidget(self.feedback)
        self.hide()

    def set_version(self, version_id: UUID | None, *, has_dal_reference: bool = True) -> None:
        selected = self.active_id if self.version_id == version_id else None
        self.version_id = version_id
        status(self.feedback, "")
        try:
            self.entries = self.catalog.version_adrs(version_id) if version_id is not None else ()
        except (ReferenceStorageError, ValueError):
            self.entries = ()
            status(self.feedback, "Impossible de lire les ADR de la version.", "error")
        if not has_dal_reference and selected is None and self.entries:
            selected = self.entries[0].adr_id
        self._refresh(selected)
        self.setVisible(version_id is not None)

    def _refresh(self, selected: UUID | None) -> None:
        with QSignalBlocker(self.tabs):
            while self.tabs.count():
                self.tabs.removeTab(self.tabs.count() - 1)
            self.tabs.addTab("Page du DAL")
            current = 0
            for entry in self.entries:
                index = self.tabs.addTab(entry.label.replace("&", "&&"))
                self.tabs.setTabToolTip(index, f"<qt>{escape(entry.label)}</qt>")
                if entry.adr_id == selected:
                    current = index
            self.tabs.setCurrentIndex(current)
        self.tabs.setVisible(bool(self.entries))
        self._select(current)

    def _select(self, index: int) -> None:
        if index < 0:
            return
        selected = self.entries[index - 1] if 0 < index <= len(self.entries) else None
        self.active_id = selected.adr_id if selected else None
        self.edit.setEnabled(selected is not None)
        self.remove.setEnabled(selected is not None)
        if self.version_id is not None:
            self.show_reference(selected)

    def add_entry(self) -> None:
        self._edit_dialog(None)

    def edit_entry(self) -> None:
        entry = next((entry for entry in self.entries if entry.adr_id == self.active_id), None)
        if entry is not None:
            self._edit_dialog(entry)

    def _edit_dialog(self, entry: VersionAdr | None) -> None:
        version = self.version_id
        if version is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Modifier l’ADR" if entry else "Associer un ADR à la version")
        dialog.setMinimumWidth(440)
        layout = QVBoxLayout(dialog)
        layout.addWidget(dashboard_hint("Le lien sera disponible pour les DAL de cette version."))
        label = QLineEdit(entry.label if entry else "")
        label.setObjectName("adr-label")
        label.setMaxLength(100)
        label.setProperty("dashboardControl", True)
        url = QLineEdit(entry.url if entry else self.address_hint())
        url.setObjectName("adr-url")
        url.setProperty("dashboardControl", True)
        url.setMaxLength(4096)
        form = QFormLayout()
        form.addRow("&Intitulé", label)
        form.addRow("&Adresse Confluence HTTPS", url)
        layout.addLayout(form)
        feedback = ReviewFeedback("")
        layout.addWidget(feedback)
        controls = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        layout.addWidget(controls)
        controls.rejected.connect(dialog.reject)
        identity = entry.adr_id if entry else uuid4()

        def apply() -> None:
            if self.version_id != version:
                dialog.reject()
                return
            try:
                encoded = bytes(https_url(url.text().strip()).toEncoded().data()).decode("ascii")
                self.catalog.save_version_adr(version, VersionAdr(identity, label.text(), encoded))
                entries = self.catalog.version_adrs(version)
            except ValueError as error:
                status(feedback, str(error), "error")
            except ReferenceStorageError:
                status(feedback, "Impossible d’enregistrer ou de relire cet ADR.", "error")
            else:
                self.entries = entries
                self._refresh(identity)
                status(self.feedback, "")
                dialog.accept()

        controls.accepted.connect(apply)
        label.setFocus()
        dialog.exec()
        dialog.deleteLater()

    def remove_entry(self) -> None:
        version, identity = self.version_id, self.active_id
        if version is None or identity is None:
            return
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        if QMessageBox.question(
            self,
            "Retirer cet ADR",
            "Retirer le lien pour tous les DAL de cette version ? "
            "La page Confluence ne sera pas modifiée.",
            yes | no,
            no,
        ) != yes or (self.version_id, self.active_id) != (version, identity):
            return
        try:
            self.catalog.remove_version_adr(version, identity)
        except ReferenceStorageError:
            status(self.feedback, "Impossible de retirer l’ADR.", "error")
            return
        self.entries = tuple(entry for entry in self.entries if entry.adr_id != identity)
        self._refresh(None)
        status(self.feedback, "")
