"""Desktop composition root for campaigns and the three-pane review workspace."""

from functools import partial
from pathlib import Path
from uuid import UUID

from PySide6.QtCore import QObject, QSignalBlocker, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .design_system import splitter, status
from .review_campaign.adapters import LocalDocumentInspector, SQLiteCampaignStore
from .review_campaign.api import CampaignId, DalId, ReviewItemSummary, ReviewStatus
from .review_campaign.application import CampaignService, MissingDocumentError
from .review_campaign.ui import CampaignHome
from .review_findings.adapters.excel_exporter import OpenpyxlReadingSheetWriter
from .review_findings.application import ReviewFindings, campaign_export_targets
from .review_findings.domain import DocumentAnchor, PageProvenance
from .review_findings.ui import ReviewFindingsPanel
from .review_workspace.adapters import (
    SQLiteReferenceCatalog,
    WordComConverter,
    read_docx_preview,
)
from .review_workspace.api import DocumentRevisionId, DocumentSelection
from .review_workspace.browser import create_browser
from .review_workspace.document_ui import DocumentPanel
from .review_workspace.docx_ui import DocxPreview
from .review_workspace.pdf_ui import QtDocumentReader
from .review_workspace.ports import ReferenceStorageError
from .review_workspace.source_ui import SourcePanel


class Workspace(QMainWindow):
    def __init__(
        self,
        profiles: QObject,
        database: Path | None = None,
        findings: ReviewFindings | None = None,
    ) -> None:
        super().__init__()
        self.review_findings = findings
        self.setWindowTitle("Document Reviewer")
        self.resize(1440, 900)
        preview = DocxPreview(profiles)
        reader = QtDocumentReader(preview)
        self.reader = reader
        self.document = DocumentPanel(WordComConverter(), read_docx_preview, reader, reader)
        preview.finished.connect(self.document.preview_finished)
        if database is None:
            app_data = Path(
                QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.AppLocalDataLocation
                )
            )
            database = app_data / "reviews.sqlite3"
        store = SQLiteCampaignStore(database)
        self.references = SQLiteReferenceCatalog(database)
        self.campaigns = CampaignService(store, self.references, LocalDocumentInspector())
        self.home = CampaignHome(self.campaigns)
        self.home.open_item.connect(self.open_item)
        self.home.campaign_selected.connect(self.remember_campaign)
        self.home.export_campaign.connect(self.export_campaign_findings)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.home)
        horizontal = splitter(Qt.Orientation.Horizontal)
        vertical = splitter(Qt.Orientation.Vertical)
        self.sources: dict[str, SourcePanel] = {}
        for name, kind in (("MegaOPEX", "megaopex"), ("Confluence", "confluence")):
            view, browser_page, _ = create_browser(profiles)
            panel = SourcePanel(
                name,
                kind,
                view,
                browser_page,
                self.references,
                self.references.source_origins(kind),
                partial(self.references.save_source_origins, kind),
            )
            vertical.addWidget(panel)
            self.sources[kind] = panel
        horizontal.addWidget(self.document)
        horizontal.addWidget(vertical)
        horizontal.setSizes([650, 790])
        vertical.setSizes([450, 450])

        self.current_id: UUID | None = None
        self.pending_item: UUID | None = None
        self.document.idle.connect(self._open_pending_item)
        self.current_selection: DocumentSelection | None = None
        self.current_campaign: CampaignId | None = None
        self.findings_dock: QDockWidget | None = None
        self.findings_panel: ReviewFindingsPanel | None = None
        self.findings_action: QAction | None = None
        self.navigation_label = QLabel("Aucun DAL sélectionné")
        controls = QHBoxLayout()
        self.back_button = QPushButton("Tableau de bord")
        self.previous_button = QPushButton("DAL précédent")
        self.next_button = QPushButton("DAL suivant")
        self.next_open_button = QPushButton("Prochain non terminé")
        self.finish_button = QPushButton("Terminer et passer au suivant")
        self.reopen_button = QPushButton("Rouvrir la relecture")
        self.export_campaign_button = QPushButton("Exporter les FDL de la campagne…")
        for button in (
            self.back_button,
            self.previous_button,
            self.next_button,
            self.next_open_button,
            self.finish_button,
            self.reopen_button,
            self.export_campaign_button,
        ):
            controls.addWidget(button)
        review_page = QWidget()
        layout = QVBoxLayout(review_page)
        layout.addLayout(controls)
        layout.addWidget(self.navigation_label)
        layout.addWidget(horizontal, 1)
        self.stack.addWidget(review_page)
        self.setCentralWidget(self.stack)
        self.message = QLabel()
        self.statusBar().addWidget(self.message)
        self.back_button.clicked.connect(self.show_home)
        self.previous_button.clicked.connect(lambda: self.move_item(-1))
        self.next_button.clicked.connect(lambda: self.move_item(1))
        self.next_open_button.clicked.connect(self.open_next_todo)
        self.finish_button.clicked.connect(self.finish_and_next)
        self.reopen_button.clicked.connect(self.reopen_current)
        self.export_campaign_button.clicked.connect(self.export_campaign_findings)
        self._update_actions()
        self._restore_selection()

    def remember_campaign(self, campaign_id: object) -> None:
        if isinstance(campaign_id, UUID):
            self.campaigns.save_selection(CampaignId(campaign_id))

    def _restore_selection(self) -> None:
        saved = self.campaigns.last_selection()
        if saved is None:
            return
        campaign_id, item_id = saved
        campaign = next(
            (item for item in self.campaigns.campaigns() if item.campaign_id == campaign_id), None
        )
        if campaign is None:
            return
        version = next(
            (
                version
                for product in self.campaigns.products(include_archived=True)
                for version in self.campaigns.versions(product.product_id)
                if version.version_id == campaign.version_id
            ),
            None,
        )
        if version is not None:
            with QSignalBlocker(self.home):
                self.home.product.setCurrentIndex(
                    self.home.product.findData(str(version.product_id))
                )
                self.home.version.setCurrentIndex(
                    self.home.version.findData(str(version.version_id))
                )
                self.home.campaign.setCurrentIndex(self.home.campaign.findData(str(campaign_id)))
        if item_id is not None:
            try:
                self.campaigns.get_item(item_id)
            except ValueError:
                return
            if self.campaigns.document_available(item_id):
                QTimer.singleShot(0, lambda: self.open_item(item_id))
            else:
                status(
                    self.message,
                    "Campagne restaurée ; le DAL courant est introuvable. "
                    "Réassociez-le depuis la liste.",
                    "error",
                )

    def _open_pending_item(self) -> None:
        item_id, self.pending_item = self.pending_item, None
        if item_id is not None:
            self.open_item(item_id)

    def open_item(self, item_id: UUID) -> None:
        if self.document.job is not None or self.document.preview_pending:
            self.pending_item = item_id
            status(self.message, "Ouverture du DAL demandé dès la fin du chargement…")
            return
        status(self.message, "")
        try:
            item = self.campaigns.get_item(item_id)
        except ValueError as error:
            status(self.message, str(error), "error")
            return
        path = Path(item.source_path)
        if not self.campaigns.document_available(item_id):
            selected, _ = QFileDialog.getOpenFileName(
                self, "Réassocier le document déplacé", filter="Documents Word (*.docx)"
            )
            if not selected:
                status(
                    self.message,
                    "Fichier manquant ou déplacé. Réassociez-le pour continuer.",
                    "error",
                )
                return
            item = self.campaigns.reattach_file(item_id, Path(selected))
            path = Path(item.source_path)
        previous_revision = item.revision.revision_id
        item = self.campaigns.item_opened(item_id)
        try:
            item = self.campaigns.refresh_file(item_id)
        except (MissingDocumentError, ValueError) as error:
            status(self.message, str(error), "error")
            return
        if item.revision.revision_id != previous_revision:
            status(
                self.message,
                "Une nouvelle révision du document a été détectée ; vérifiez de nouveau le DAL.",
                "error",
            )
        self.current_id = item_id
        self.current_campaign = item.campaign_id
        self.current_selection = DocumentSelection(
            item_id, DocumentRevisionId(item.revision.revision_id), item.name, item.document_version
        )
        self.campaigns.save_selection(item.campaign_id, item_id)
        campaign = next(
            (
                entry
                for entry in self.campaigns.campaigns()
                if entry.campaign_id == item.campaign_id
            ),
            None,
        )
        self.navigation_label.setText(
            f"{item.name} · version du DAL {item.document_version or 'non renseignée'} · "
            f"campagne {campaign.name if campaign else 'inconnue'}"
        )
        self.document.load(path, self.document.word_export.isChecked())
        if self.review_findings is not None:
            self.attach_review_findings(item.campaign_id, item.dal_id)
        try:
            megaopex, confluence = self.references.references(item_id)
        except ReferenceStorageError:
            for source in self.sources.values():
                source.clear_item()
            status(self.message, "Impossible de lire les références. Rouvrez ce DAL.", "error")
        else:
            self.sources["megaopex"].select_item(item_id, megaopex)
            self.sources["confluence"].select_item(item_id, confluence)
        self.stack.setCurrentIndex(1)
        self._update_actions(item.status)

    def show_home(self) -> None:
        self.pending_item = None
        if self.findings_dock is not None:
            self.findings_dock.hide()
        for source in self.sources.values():
            source.clear_item()
        self.current_id = None
        self.current_campaign = None
        self.current_selection = None
        self.stack.setCurrentIndex(0)
        self.home.refresh_table()
        self._update_actions()

    def _items(self) -> tuple[ReviewItemSummary, ...]:
        if self.current_campaign is None:
            return ()
        return self.campaigns.dashboard(self.current_campaign)

    def move_item(self, offset: int) -> None:
        items = self._items()
        if self.current_id is None or not items:
            return
        index = next((i for i, item in enumerate(items) if item.item_id == self.current_id), -1)
        target = index + offset
        if 0 <= target < len(items):
            self.open_item(items[target].item_id)

    def open_next_todo(self) -> None:
        items = self._items()
        if not items:
            return
        index = next((i for i, item in enumerate(items) if item.item_id == self.current_id), -1)
        ordered = items[index + 1 :] + items[: index + 1]
        target = next((item for item in ordered if item.status is not ReviewStatus.DONE), None)
        if target is not None:
            self.open_item(target.item_id)
        else:
            status(self.message, "Tous les DAL de la campagne sont terminés.", "success")

    def finish_and_next(self) -> None:
        if self.current_id is None:
            return
        self.campaigns.set_status(self.current_id, True)
        self.open_next_todo()
        self.home.refresh_table()

    def reopen_current(self) -> None:
        if self.current_id is not None:
            self.campaigns.set_status(self.current_id, False)
            self.open_item(self.current_id)
            self.home.refresh_table()

    def _update_actions(self, state: ReviewStatus | None = None) -> None:
        active = self.current_id is not None
        self.previous_button.setEnabled(active)
        self.next_button.setEnabled(active)
        self.next_open_button.setEnabled(active)
        self.finish_button.setEnabled(active and state is not ReviewStatus.DONE)
        self.reopen_button.setEnabled(active and state is ReviewStatus.DONE)
        self.export_campaign_button.setEnabled(self.current_campaign is not None)

    def attach_review_findings(self, campaign_id: CampaignId, dal_id: DalId) -> None:
        if self.review_findings is None:
            return
        if self.findings_panel is not None:
            self.reader.revision_changed.disconnect(self.findings_panel.refresh)
            self.reader.text.selectionChanged.disconnect(self.findings_panel.refresh_action_state)
        if self.findings_dock is not None:
            if self.findings_action is not None:
                self.menuBar().removeAction(self.findings_action)
            self.removeDockWidget(self.findings_dock)
            self.findings_dock.deleteLater()
        panel = ReviewFindingsPanel(
            self.review_findings,
            OpenpyxlReadingSheetWriter(),
            campaign_id=campaign_id,
            dal_id=dal_id,
            revision=lambda: self.reader.revision_id,
            selected_anchor=self._selected_anchor,
            navigate=lambda anchor: self.reader.navigate_to(
                anchor.location, anchor.logical_position
            ),
            source_path=lambda: self.document.current_path,
        )
        self.reader.revision_changed.connect(panel.refresh)
        self.reader.text.selectionChanged.connect(panel.refresh_action_state)
        dock = QDockWidget("Remarques", self)
        dock.setObjectName("reviewFindingsDock")
        dock.setWidget(panel)
        dock.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        dock.hide()
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        self.findings_action = dock.toggleViewAction()
        self.menuBar().addAction(self.findings_action)
        self.findings_panel = panel
        self.findings_dock = dock

    def _selected_anchor(self) -> DocumentAnchor | None:
        selected = self.reader.selected_text_and_location()
        revision_id = self.reader.revision_id
        if selected is None or revision_id is None:
            return None
        excerpt, location, logical_position, page = selected
        return DocumentAnchor(
            revision_id=revision_id,
            location=location,
            page=page,
            page_provenance=PageProvenance.MANUAL
            if page is not None and location is None
            else None,
            excerpt=excerpt,
            logical_position=logical_position,
        )

    def export_campaign_findings(self, selected_campaign: CampaignId | None = None) -> None:
        campaign_id = selected_campaign or self.current_campaign or self.home.current_campaign
        if campaign_id is None or self.review_findings is None:
            status(self.message, "Sélectionnez une campagne avant l’export.", "error")
            return
        items = self.campaigns.dashboard(campaign_id)
        if not items:
            status(self.message, "Cette campagne ne contient aucun DAL.", "error")
            return
        stale_count = sum(
            finding.anchor is not None
            and finding.revision_id != DocumentRevisionId(item.revision_id)
            for item in items
            for finding in self.review_findings.list_for_dal(campaign_id, item.dal_id)
        )
        if stale_count:
            status(
                self.message,
                f"{stale_count} ancrage(s) concernent une ancienne révision. "
                "Ouvrez les DAL concernés et réassociez leurs remarques avant l’export.",
                "error",
            )
            return
        directory = QFileDialog.getExistingDirectory(self, "Dossier des fiches de lecture")
        if not directory:
            return
        destination = Path(directory)
        sources = [
            (item.dal_id, Path(self.campaigns.get_item(item.item_id).source_path).name)
            for item in items
        ]
        targets = campaign_export_targets(sources, destination)
        existing = any(target.exists() for target in targets)
        overwrite = False
        if existing:
            answer = QMessageBox.question(
                self,
                "Remplacer les fiches existantes ?",
                "Au moins une fiche existe déjà. Voulez-vous remplacer les fichiers concernés ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            overwrite = True
        try:
            exports = self.review_findings.export_campaign(
                campaign_id=campaign_id,
                dal_sources=sources,
                destination_directory=destination,
                writer=OpenpyxlReadingSheetWriter(),
                overwrite=overwrite,
            )
            status(self.message, f"{len(exports)} fiches de lecture générées.", "success")
        except (OSError, ValueError) as error:
            status(
                self.message,
                f"Les fiches de lecture n’ont pas pu être créées : {error}",
                "error",
            )

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.document.job is not None:
            status(self.message, "Attendez la fin de l’ouverture du document.", "error")
            event.ignore()
        else:
            super().closeEvent(event)
