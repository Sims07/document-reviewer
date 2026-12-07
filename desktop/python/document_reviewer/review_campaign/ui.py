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

from ..design_system import (
    DocumentTable,
    OperationCover,
    StatusMetric,
    VisualState,
    dashboard_hint,
    dashboard_surface,
    document_table,
    page_title,
    primary_button,
    set_cell_state,
    status,
)
from ..operation_ui import OperationRunner
from .api import CampaignId, DalId, ProductId, ProductVersionId, ReviewStatus
from .application import CampaignService

_REVIEW_PRESENTATION = {
    ReviewStatus.TODO: ("À traiter", VisualState.PENDING),
    ReviewStatus.IN_PROGRESS: ("En cours", VisualState.PROGRESS),
    ReviewStatus.DONE: ("Terminé", VisualState.SUCCESS),
}


class CampaignHome(QWidget):
    open_item = Signal(object)
    campaign_selected = Signal(object)
    export_campaign = Signal(object)

    def __init__(
        self,
        service: CampaignService,
        count_findings: Callable[[CampaignId, DalId], int | None] | None = None,
        *,
        operations: OperationRunner | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.operations = operations or OperationRunner(OperationCover(self))
        self.count_findings = count_findings
        self.current_campaign: CampaignId | None = None
        self.rows: dict[int, UUID] = {}
        self.message = dashboard_hint("Les données de relecture restent sur ce poste.")
        self.message.setWordWrap(True)
        self.product = QComboBox()
        self.product.setAccessibleName("Produit")
        self.version = QComboBox()
        self.version.setAccessibleName("Version du produit")
        self.campaign = QComboBox()
        self.campaign.setAccessibleName("Campagne de relecture")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher un DAL…")
        self.search.setAccessibleName("Rechercher un DAL")
        self.search.setClearButtonEnabled(True)
        self.search.setProperty("dashboardControl", True)
        self.filter = QComboBox()
        self.filter.setAccessibleName("Filtrer par statut")
        self.filter.addItem("Tous les statuts", "")
        for value, (label, _) in _REVIEW_PRESENTATION.items():
            self.filter.addItem(label, value.value)
        for combo in (self.product, self.version, self.campaign, self.filter):
            combo.setProperty("dashboardControl", True)
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(12)
        self.progress = QProgressBar()
        self.progress.setProperty("dashboardProgress", True)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Avancement de la campagne")
        self.stats = dashboard_hint()
        self.stats.setWordWrap(True)
        self.completion = QLabel()
        self.completion.setProperty("heading", True)
        self.metrics = {
            value: StatusMetric(label, tone)
            for value, (label, tone) in _REVIEW_PRESENTATION.items()
        }
        self.empty_state = dashboard_hint()
        self.empty_state.setWordWrap(True)
        self.table = DocumentTable(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                "DAL",
                "Version DAL",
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
        controls.addWidget(self.search, 1)
        controls.addWidget(self.filter)
        for button in (self.import_files, self.import_folder, self.export_campaign_button):
            controls.addWidget(button)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(page_title("Campagnes de relecture"))
        heading.addWidget(dashboard_hint("Retrouvez vos DAL et suivez leur avancement."))
        header.addLayout(heading, 1)
        header.addWidget(management, alignment=Qt.AlignmentFlag.AlignTop)

        selection = dashboard_surface()
        selectors = QHBoxLayout(selection)
        selectors.setContentsMargins(12, 8, 12, 9)
        selectors.setSpacing(14)
        for caption, control, weight in (
            ("Produit", self.product, 2),
            ("Version produit", self.version, 1),
            ("Campagne", self.campaign, 2),
        ):
            field = QVBoxLayout()
            field.setSpacing(3)
            field_label = dashboard_hint(caption)
            field_label.setBuddy(control)
            field.addWidget(field_label)
            field.addWidget(control)
            selectors.addLayout(field, weight)

        overview = QHBoxLayout()
        overview.setSpacing(8)
        for metric in self.metrics.values():
            overview.addWidget(metric, 1)
        progress_panel = dashboard_surface()
        progress_layout = QVBoxLayout(progress_panel)
        progress_layout.setContentsMargins(12, 8, 12, 8)
        progress_layout.setSpacing(4)
        progress_layout.addWidget(self.completion)
        progress_layout.addWidget(self.progress)
        progress_layout.addWidget(self.stats)
        overview.addWidget(progress_panel, 2)

        self.open_button = primary_button("Ouvrir le DAL")
        self.open_button.setDefault(True)
        self.open_button.setEnabled(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(9)
        layout.addLayout(header)
        layout.addWidget(selection)
        layout.addLayout(overview)
        layout.addLayout(controls)
        layout.addWidget(self.empty_state)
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
            self._import(lambda: [Path(name) for name in names])

    def import_directory(self) -> None:
        if self.current_campaign is None:
            self._error("Sélectionnez ou créez une campagne.")
            return
        directory = QFileDialog.getExistingDirectory(self, "Importer un dossier de DAL")
        if directory:
            self._import(
                lambda: sorted(
                    path for path in Path(directory).rglob("*") if path.suffix.lower() == ".docx"
                )
            )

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

    def _import(self, select_paths: Callable[[], list[Path]]) -> None:
        campaign_id = self.current_campaign
        if campaign_id is None:
            self._error("Sélectionnez ou créez une campagne.")
            return
        version, accepted = QInputDialog.getText(
            self, "Version documentaire", "Version du DAL (facultatif)"
        )
        if not accepted:
            return
        service = self.service

        def import_batch() -> tuple[int, int]:
            paths = select_paths()
            imported = len(service.import_documents(campaign_id, paths, version))
            return imported, len(paths) - imported

        def display_result(result: tuple[int, int]) -> None:
            imported, duplicates = result
            self.refresh_table()
            message = f"{imported} DAL importé(s)."
            if duplicates:
                message += f" {duplicates} doublon(s) de la campagne ignoré(s)."
            status(self.message, message, "success")

        self.operations.run(
            "Import des DAL",
            import_batch,
            display_result,
            lambda: self._error("Import impossible. Vérifiez que les fichiers Word sont lisibles."),
        )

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
            self._update_overview(0, 0, 0, 0)
            self.empty_state.setText("Créez un produit, une version et une campagne.")
            self.empty_state.show()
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
                "Disponible" if item.source_available else "Introuvable",
                _REVIEW_PRESENTATION[item.status][0],
                "Associée" if item.has_megaopex_reference else "À associer",
                "Associée" if item.has_confluence_reference else "À associer",
                str(count) if count is not None else "Indisponible",
                item.last_modified.astimezone().strftime("%d/%m/%Y %H:%M"),
            ]
            markers = {
                2: VisualState.SUCCESS if item.source_available else VisualState.WARNING,
                3: _REVIEW_PRESENTATION[item.status][1],
                4: VisualState.SUCCESS if item.has_megaopex_reference else VisualState.PENDING,
                5: VisualState.SUCCESS if item.has_confluence_reference else VisualState.PENDING,
            }
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column in markers:
                    set_cell_state(cell, markers[column])
                cell.setData(Qt.ItemDataRole.UserRole, str(item.item_id))
                tooltip = (
                    "Fichier manquant ou déplacé"
                    if column == 2 and not item.source_available
                    else value
                )
                cell.setToolTip(tooltip)
                self.table.setItem(row, column, cell)
        self.table.setSortingEnabled(True)
        total = len(data)
        done = sum(item.status is ReviewStatus.DONE for item in data)
        todo = sum(item.status is ReviewStatus.TODO for item in data)
        working = total - todo - done
        linked = sum(item.has_megaopex_reference and item.has_confluence_reference for item in data)
        self._update_overview(todo, working, done, linked)
        if not total:
            self.empty_state.setText("Aucun DAL dans cette campagne. Importez des documents.")
        elif not visible:
            self.empty_state.setText("Aucun DAL ne correspond à la recherche ou au statut choisi.")
        self.empty_state.setVisible(not visible)
        self._selection_changed()

    def _update_overview(self, todo: int, working: int, done: int, linked: int) -> None:
        self.metrics[ReviewStatus.TODO].set_count(todo)
        self.metrics[ReviewStatus.IN_PROGRESS].set_count(working)
        self.metrics[ReviewStatus.DONE].set_count(done)
        total = todo + working + done
        self.completion.setText(f"{done} / {total} terminés")
        self.progress.setValue(round(done * 100 / total) if total else 0)
        self.progress.setAccessibleDescription(self.completion.text())
        self.stats.setText(f"{total} DAL · {linked} avec les deux références associées")

    def _selection_changed(self) -> None:
        self.open_button.setEnabled(bool(self.table.selectedItems()))

    def _export_campaign(self) -> None:
        if self.current_campaign is not None:
            self.export_campaign.emit(self.current_campaign)

    def select_item(self, item_id: UUID) -> None:
        # Use the cell identity: sorting can change the visible row indices.
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 0)
            if cell is not None and cell.data(Qt.ItemDataRole.UserRole) == str(item_id):
                self.table.selectRow(row)
                self.table.scrollToItem(cell)
                return

    def open_selected(self) -> None:
        selected = self.table.selectedItems()
        if not selected:
            return
        item_id = selected[0].data(Qt.ItemDataRole.UserRole)
        if item_id:
            self.open_item.emit(UUID(item_id))

    def _error(self, message: str) -> None:
        status(self.message, message, "error")
        QMessageBox.warning(self, "Relecture", message)
