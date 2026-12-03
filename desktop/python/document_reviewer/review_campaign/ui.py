"""Accessible local campaign dashboard and selection flow."""

from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..design_system import document_table, page_title, primary_button, status
from .api import CampaignId, DalId, ProductId, ProductVersionId, ReviewStatus
from .application import CampaignService


class CampaignHome(QWidget):
    open_item = Signal(object)
    campaign_selected = Signal(object)
    export_campaign = Signal(object)

    def __init__(
        self,
        service: CampaignService,
        count_findings: Callable[[CampaignId, DalId], int | None] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.count_findings = count_findings
        self.current_campaign: CampaignId | None = None
        self.rows: dict[int, UUID] = {}
        self.message = QLabel("Les données de relecture restent sur ce poste.")
        self.product = QComboBox()
        self.product.setAccessibleName("Produit")
        self.version = QComboBox()
        self.version.setAccessibleName("Version du produit")
        self.campaign = QComboBox()
        self.campaign.setAccessibleName("Campagne de relecture")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher un DAL…")
        self.search.setAccessibleName("Rechercher un DAL")
        self.filter = QComboBox()
        self.filter.setAccessibleName("Filtrer par statut")
        self.filter.addItem("Tous les statuts", "")
        for value, label in (
            (ReviewStatus.TODO, "À traiter"),
            (ReviewStatus.IN_PROGRESS, "En cours"),
            (ReviewStatus.DONE, "Terminé"),
        ):
            self.filter.addItem(label, value.value)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Avancement de la campagne")
        self.stats = QLabel()
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                "DAL",
                "Version du document",
                "Fichier",
                "Statut",
                "MegaOPEX",
                "Confluence",
                "Remarques",
                "Modifié",
            ]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.setAccessibleName("Documents de la campagne")
        document_table(self.table)

        controls = QHBoxLayout()
        self.manage_menu = QMenu(self)
        self.add_product = self.manage_menu.addAction("Nouveau produit…")
        self.add_version = self.manage_menu.addAction("Nouvelle version…")
        self.add_campaign = self.manage_menu.addAction("Nouvelle campagne…")
        self.manage_menu.addSeparator()
        self.manage = self.manage_menu.addAction("Gérer l’élément sélectionné…")
        management = QPushButton("Gérer les campagnes")
        management.setMenu(self.manage_menu)
        self.import_files = QPushButton("Importer des DAL…")
        self.import_folder = QPushButton("Importer un dossier…")
        self.export_campaign_button = QPushButton("Exporter les FDL…")
        controls.addWidget(management)
        controls.addStretch(1)
        for button in (self.import_files, self.import_folder, self.export_campaign_button):
            controls.addWidget(button)
        selectors = QHBoxLayout()
        for label, control in (
            ("Produit", self.product),
            ("Version produit", self.version),
            ("Campagne", self.campaign),
        ):
            selectors.addWidget(QLabel(label))
            selectors.addWidget(control, 1)
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.filter)
        self.open_button = primary_button("Ouvrir le DAL")
        self.open_button.setDefault(True)
        self.open_button.setEnabled(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(10)
        layout.addWidget(page_title("Campagnes de relecture"))
        layout.addLayout(selectors)
        layout.addLayout(controls)
        layout.addWidget(self.stats)
        layout.addWidget(self.progress)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        footer = QHBoxLayout()
        footer.addWidget(self.message, 1)
        footer.addWidget(self.open_button)
        layout.addLayout(footer)

        self.add_product.triggered.connect(self.create_product)
        self.add_version.triggered.connect(self.create_version)
        self.add_campaign.triggered.connect(self.create_campaign)
        self.manage.triggered.connect(self.manage_selected)
        self.product.currentIndexChanged.connect(self.refresh_versions)
        self.version.currentIndexChanged.connect(self.refresh_campaigns)
        self.campaign.currentIndexChanged.connect(self.refresh_table)
        self.search.textChanged.connect(self.refresh_table)
        self.filter.currentIndexChanged.connect(self.refresh_table)
        self.import_files.clicked.connect(self.import_documents)
        self.import_folder.clicked.connect(self.import_directory)
        self.open_button.clicked.connect(self.open_selected)
        self.export_campaign_button.clicked.connect(self._export_campaign)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.cellActivated.connect(lambda _row, _column: self.open_selected())
        self.refresh_products()

    def _selected_id(self, combo: QComboBox) -> UUID | None:
        value = combo.currentData()
        return UUID(str(value)) if value else None

    def refresh_products(self) -> None:
        selected = self.product.currentData()
        self.product.blockSignals(True)
        self.product.clear()
        for item in self.service.products(include_archived=True):
            suffix = " · archivé" if item.archived else ""
            self.product.addItem(f"{item.name}{suffix}", str(item.product_id))
        index = self.product.findData(selected)
        self.product.setCurrentIndex(max(0, index))
        self.product.blockSignals(False)
        self.refresh_versions()

    def refresh_versions(self, *_: object) -> None:
        product_id = self._selected_id(self.product)
        selected = self.version.currentData()
        self.version.blockSignals(True)
        self.version.clear()
        if product_id:
            for item in self.service.versions(ProductId(product_id)):
                suffix = " · archivée" if item.archived else ""
                self.version.addItem(f"{item.name}{suffix}", str(item.version_id))
        index = self.version.findData(selected)
        self.version.setCurrentIndex(max(0, index))
        self.version.blockSignals(False)
        self.refresh_campaigns()

    def refresh_campaigns(self, *_: object) -> None:
        version_id = self._selected_id(self.version)
        selected = self.campaign.currentData()
        self.campaign.blockSignals(True)
        self.campaign.clear()
        campaigns = self.service.campaigns(ProductVersionId(version_id)) if version_id else ()
        if not campaigns:
            campaigns = self.service.campaigns()
        for item in campaigns:
            suffix = " · archivée" if item.archived else ""
            self.campaign.addItem(f"{item.name}{suffix}", str(item.campaign_id))
        index = self.campaign.findData(selected)
        self.campaign.setCurrentIndex(max(0, index))
        self.campaign.blockSignals(False)
        self.refresh_table()

    def create_product(self) -> None:
        name, accepted = QInputDialog.getText(self, "Nouveau produit", "Nom du produit")
        if accepted:
            try:
                self.service.create_product(name)
                self.refresh_products()
                status(self.message, "Produit créé.", "success")
            except ValueError as error:
                self._error(str(error))

    def create_version(self) -> None:
        product_id = self._selected_id(self.product)
        if product_id is None:
            self._error("Créez ou sélectionnez d’abord un produit.")
            return
        name, accepted = QInputDialog.getText(self, "Nouvelle version", "Version du produit")
        if accepted:
            try:
                self.service.create_version(ProductId(product_id), name)
                self.refresh_versions()
                status(self.message, "Version créée.", "success")
            except ValueError as error:
                self._error(str(error))

    def create_campaign(self) -> None:
        version_id = self._selected_id(self.version)
        if version_id is None:
            self._error("Créez ou sélectionnez d’abord une version du produit.")
            return
        name, accepted = QInputDialog.getText(self, "Nouvelle campagne", "Nom de la campagne")
        if accepted:
            try:
                self.service.create_campaign(ProductVersionId(version_id), name)
                self.refresh_campaigns()
                status(self.message, "Campagne créée.", "success")
            except (ValueError, RuntimeError) as error:
                self._error(str(error))

    def import_documents(self) -> None:
        if self.current_campaign is None:
            self._error("Sélectionnez ou créez une campagne.")
            return
        names, _ = QFileDialog.getOpenFileNames(
            self, "Importer des DAL", filter="Documents Word (*.docx)"
        )
        if names:
            self._import([Path(name) for name in names])

    def import_directory(self) -> None:
        if self.current_campaign is None:
            self._error("Sélectionnez ou créez une campagne.")
            return
        directory = QFileDialog.getExistingDirectory(self, "Importer un dossier de DAL")
        if directory:
            paths = sorted(
                path for path in Path(directory).rglob("*") if path.suffix.lower() == ".docx"
            )
            self._import(paths)

    def manage_selected(self) -> None:
        targets = ["Produit"]
        if self._selected_id(self.version):
            targets.append("Version produit")
        if self._selected_id(self.campaign):
            targets.append("Campagne")
        target, accepted = QInputDialog.getItem(self, "Gérer", "Élément", targets, 0, False)
        if not accepted:
            return
        identifier = {
            "Produit": self._selected_id(self.product),
            "Version produit": self._selected_id(self.version),
            "Campagne": self._selected_id(self.campaign),
        }[target]
        if identifier is None:
            return
        action, accepted = QInputDialog.getItem(
            self, "Gérer", "Action", ["Renommer", "Archiver"], 0, False
        )
        if not accepted:
            return
        try:
            if action == "Renommer":
                name, accepted = QInputDialog.getText(self, "Renommer", "Nouveau nom")
                if not accepted:
                    return
                if target == "Produit":
                    self.service.rename_product(ProductId(identifier), name)
                elif target == "Version produit":
                    self.service.rename_version(ProductVersionId(identifier), name)
                else:
                    self.service.rename_campaign(CampaignId(identifier), name)
            else:
                confirmation = QMessageBox.question(
                    self,
                    "Archiver",
                    "Archiver sans supprimer l’historique ?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if confirmation is not QMessageBox.StandardButton.Yes:
                    return
                if target == "Produit":
                    self.service.archive_product(ProductId(identifier))
                elif target == "Version produit":
                    self.service.archive_version(ProductVersionId(identifier))
                else:
                    self.service.archive_campaign(CampaignId(identifier))
            self.refresh_products()
            status(self.message, "Modification enregistrée.", "success")
        except (ValueError, RuntimeError) as error:
            self._error(str(error))

    def _import(self, paths: list[Path]) -> None:
        campaign_id = self.current_campaign
        if campaign_id is None:
            self._error("Sélectionnez ou créez une campagne.")
            return
        version, accepted = QInputDialog.getText(
            self, "Version documentaire", "Version du DAL (facultatif)"
        )
        if not accepted:
            return
        try:
            items = self.service.import_documents(campaign_id, paths, version)
            self.refresh_table()
            duplicates = len(paths) - len(items)
            message = f"{len(items)} DAL importé(s)."
            if duplicates:
                message += f" {duplicates} doublon(s) de la campagne ignoré(s)."
            status(self.message, message, "success")
        except (ValueError, OSError) as error:
            self._error(str(error))

    def refresh_table(self, *_: object) -> None:
        campaign_id = self._selected_id(self.campaign)
        previous_campaign = self.current_campaign
        self.current_campaign = CampaignId(campaign_id) if campaign_id else None
        if self.current_campaign != previous_campaign:
            self.campaign_selected.emit(self.current_campaign)
        self.rows.clear()
        if self.current_campaign is None:
            self.table.setRowCount(0)
            self.open_button.setEnabled(False)
            self.export_campaign_button.setEnabled(False)
            self.progress.setValue(0)
            self.stats.setText("Créez un produit, une version et une campagne pour commencer.")
            return
        self.export_campaign_button.setEnabled(True)
        data = self.service.dashboard(self.current_campaign)
        query = self.search.text().casefold()
        selected_status = self.filter.currentData()
        visible = [
            item
            for item in data
            if query in item.name.casefold()
            and (not selected_status or item.status.value == selected_status)
        ]
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(visible))
        for row, item in enumerate(visible):
            self.rows[row] = item.item_id
            count = (
                self.count_findings(item.campaign_id, item.dal_id)
                if self.count_findings is not None
                else None
            )
            values = [
                item.name,
                item.document_version or "—",
                "Disponible" if item.source_available else "Manquant ou déplacé",
                self._status_label(item.status),
                "Associée" if item.has_megaopex_reference else "À associer",
                "Associée" if item.has_confluence_reference else "À associer",
                str(count) if count is not None else "Indisponible",
                item.last_modified.astimezone().strftime("%d/%m/%Y %H:%M"),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setData(Qt.ItemDataRole.UserRole, str(item.item_id))
                cell.setToolTip(value)
                self.table.setItem(row, column, cell)
        self.table.setSortingEnabled(True)
        total = len(data)
        done = sum(item.status is ReviewStatus.DONE for item in data)
        todo = sum(item.status is ReviewStatus.TODO for item in data)
        working = total - todo - done
        linked = sum(item.has_megaopex_reference and item.has_confluence_reference for item in data)
        self.progress.setFormat(f"{done}/{total} DAL terminés · %p %")
        self.progress.setValue(round(done * 100 / total) if total else 0)
        self.stats.setText(
            f"{total} DAL · {todo} à traiter · {working} en cours · {done} terminés · "
            f"{linked} avec les deux références associées"
        )
        self._selection_changed()

    def _selection_changed(self) -> None:
        self.open_button.setEnabled(bool(self.table.selectedItems()))

    def _export_campaign(self) -> None:
        if self.current_campaign is not None:
            self.export_campaign.emit(self.current_campaign)

    def open_selected(self) -> None:
        selected = self.table.selectedItems()
        if not selected:
            return
        item_id = selected[0].data(Qt.ItemDataRole.UserRole)
        if item_id:
            self.open_item.emit(UUID(item_id))

    @staticmethod
    def _status_label(value: ReviewStatus) -> str:
        return {
            ReviewStatus.TODO: "À traiter",
            ReviewStatus.IN_PROGRESS: "En cours",
            ReviewStatus.DONE: "Terminé",
        }[value]

    def _error(self, message: str) -> None:
        status(self.message, message, "error")
        QMessageBox.warning(self, "Relecture", message)
