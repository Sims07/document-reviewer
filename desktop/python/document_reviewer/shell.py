"""Desktop composition root for campaigns and the three-pane review workspace."""

from functools import partial
from pathlib import Path
from uuid import UUID

from PySide6.QtCore import QObject, QSignalBlocker, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QKeyEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .design_system import CompactToolbar, heading, status
from .review_campaign.adapters import LocalDocumentInspector, SQLiteCampaignStore
from .review_campaign.api import CampaignId, DalId, ReviewItemSummary, ReviewStatus
from .review_campaign.application import CampaignService, MissingDocumentError
from .review_campaign.ui import CampaignHome
from .review_findings.adapters.excel_exporter import OpenpyxlReadingSheetWriter
from .review_findings.adapters.word_comments import read_word_comments
from .review_findings.api import PersistenceError, ReviewFinding
from .review_findings.application import ReviewFindings, campaign_export_targets
from .review_findings.domain import DocumentAnchor, PageProvenance
from .review_findings.ui import ReviewFindingsPanel
from .review_layout import ReviewArrangement, ReviewLayout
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
from .review_workspace.word_copy import WordReviewCopyStore, copy_windows_file
from .review_workspace.word_native_ui import NativeWordPane
from .workspace_preferences import WorkspacePreferences


class WorkspacePages(QStackedWidget):
    def __init__(self) -> None:
        super().__init__()
        self.currentChanged.connect(self.updateGeometry)

    def minimumSizeHint(self) -> QSize:
        current = self.currentWidget()
        return current.minimumSizeHint() if current is not None else super().minimumSizeHint()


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
        self.document = DocumentPanel(
            WordComConverter(),
            read_docx_preview,
            reader,
            reader,
            self.change_document_zoom,
            partial(self.maximize_panel, "document"),
        )
        preview.finished.connect(self.document.preview_finished)
        if database is None:
            app_data = Path(
                QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.AppLocalDataLocation
                )
            )
            database = app_data / "reviews.sqlite3"
        self.preferences = WorkspacePreferences(database.with_name("review-workspace.ini"))
        self.word_copies = WordReviewCopyStore(
            database.parent / "word-review-copies", copy_windows_file
        )
        self.native_word = NativeWordPane()
        self.reader.tabs.setTabText(0, "Aperçu Word")
        self.reader.tabs.addTab(self.native_word, "Word natif")
        self.reader.tabs.setTabEnabled(self.reader.tabs.indexOf(self.native_word), False)
        self.native_word.failed.connect(self._native_failed)
        self.native_word.released.connect(self._native_released)
        self.native_action = self.document.toolbar.command(
            "Utiliser Word natif (expérimental)", self.toggle_native_word
        )
        self.native_action.setCheckable(True)
        self.document.can_load = lambda: not self.native_word.busy()
        self.native_attempted: UUID | None = None
        self.document_zoom = self.preferences.integer("display/document-zoom", 0, 0, 250)
        if 0 < self.document_zoom < 50:
            self.document_zoom = 0
        self.reader.set_zoom(self.document_zoom)
        store = SQLiteCampaignStore(database)
        self.references = SQLiteReferenceCatalog(database)
        self.campaigns = CampaignService(store, self.references, LocalDocumentInspector())
        if findings is not None:
            findings.word_comments = self._saved_word_findings
        self.home = CampaignHome(
            self.campaigns,
            self._count_findings if findings is not None else None,
        )
        self.home.open_item.connect(self.open_item)
        self.home.campaign_selected.connect(self.remember_campaign)
        self.home.export_campaign.connect(self.export_campaign_findings)
        self.stack = WorkspacePages()
        self.stack.addWidget(self.home)
        self.sources: dict[str, SourcePanel] = {}
        for name, kind in (("MegaOPEX", "megaopex"), ("Confluence", "confluence")):
            view, browser_page, _ = create_browser(profiles)
            panel = SourcePanel(
                name,
                kind,
                view,
                browser_page,
                self.references,
                self.references.source_access(kind),
                partial(self.references.save_source_origins, kind),
                partial(self.save_source_zoom, kind),
                partial(self.maximize_panel, kind),
            )
            panel.set_zoom(
                self.preferences.integer(f"display/{kind}-zoom", 100, 50, 250), persist=False
            )
            self.sources[kind] = panel
        self.review_layout = ReviewLayout(
            self.document,
            self.sources["megaopex"],
            self.sources["confluence"],
            self.preferences,
        )

        self.current_id: UUID | None = None
        self.pending_item: UUID | None = None
        self.document.idle.connect(self._restore_reading_position)
        self.document.idle.connect(self._open_pending_item)
        self.document.idle.connect(self._try_native_word)
        self.current_selection: DocumentSelection | None = None
        self.current_campaign: CampaignId | None = None
        self.findings_dock: QDockWidget | None = None
        self.findings_panel: ReviewFindingsPanel | None = None
        self.toolbar = CompactToolbar("Navigation", "Actions de relecture")
        self.navigation_label = heading("Aucun DAL sélectionné")
        self.navigation_label.setTextFormat(Qt.TextFormat.PlainText)
        self.navigation_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.back_button = self.toolbar.command("Tableau de bord", self.show_home, "Retour aux DAL")
        self.findings_action = self.toolbar.command(
            "Remarques", self.toggle_findings, "Remarques", follow_label=True
        )
        self.findings_action.setEnabled(False)
        self.finish_button = self.toolbar.command(
            "Terminer et passer au suivant", self.finish_and_next, "Terminer et suivant"
        )
        self.previous_button = self.toolbar.command(
            "DAL précédent", lambda: self.move_item(-1), "←"
        )
        self.next_button = self.toolbar.command("DAL suivant", lambda: self.move_item(1), "→")
        self.next_open_button = self.toolbar.command("Prochain non terminé", self.open_next_todo)
        self.reopen_button = self.toolbar.command("Rouvrir la relecture", self.reopen_current)
        self.export_campaign_button = self.toolbar.command(
            "Exporter les FDL de la campagne…", self.export_campaign_findings
        )
        self.arrangement_actions: dict[ReviewArrangement, QAction] = {}
        self.arrangement_picker = QComboBox()
        self.arrangement_picker.setAccessibleName("Disposition des panneaux")
        for arrangement, label in (
            (ReviewArrangement.TRIPTYCH, "Disposition · Triptyque"),
            (ReviewArrangement.DOCUMENT, "Disposition · Lecture du DAL"),
            (ReviewArrangement.MEGAOPEX, "Disposition · Comparer DAL et MegaOPEX"),
            (ReviewArrangement.CONFLUENCE, "Disposition · Comparer DAL et Confluence"),
        ):
            action = self.toolbar.command(label, partial(self.review_layout.select, arrangement))
            action.setCheckable(True)
            self.arrangement_actions[arrangement] = action
            self.arrangement_picker.addItem(label.removeprefix("Disposition · "), arrangement.value)
        self.arrangement_picker.currentIndexChanged.connect(self._select_arrangement)
        self.restore_layout_action = self.toolbar.command(
            "Restaurer la disposition (Échap)", self.review_layout.restore
        )
        self.escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.escape.activated.connect(self.review_layout.restore)
        self.review_layout.changed.connect(self.update_layout_actions)
        self.stack.currentChanged.connect(self.update_layout_actions)
        self.update_layout_actions()
        self.compact_action = self.toolbar.command("Commandes dans les menus", self.toggle_compact)
        self.compact_action.setCheckable(True)
        self.set_compact(self.preferences.text("display/compact") == "true")
        self.toolbar.command("Réinitialiser les préférences d’affichage", self.reset_display)

        review_page = QWidget()
        layout = QVBoxLayout(review_page)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(4)
        context = QHBoxLayout()
        context.addWidget(self.navigation_label, 1)
        context.addWidget(self.arrangement_picker)
        layout.addLayout(context)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.review_layout, 1)
        self.stack.addWidget(review_page)
        self.setCentralWidget(self.stack)
        self.message = QLabel()
        self.statusBar().addWidget(self.message)
        self._update_actions()
        self._restore_selection()

    def toggle_native_word(self) -> None:
        if self.native_action.isChecked():
            self.native_attempted = None
            self._try_native_word()
        elif self.native_word.busy() and not self.native_word.detach():
            self.native_action.setChecked(True)
            status(
                self.message,
                "Terminez l’ouverture ou fermez Word avant de changer de mode.",
                "error",
            )

    def _try_native_word(self) -> None:
        if (
            not self.native_action.isChecked()
            or self.current_id is None
            or self.current_selection is None
            or self.native_attempted == self.current_id
            or self.native_word.busy()
            or self.document.job is not None
            or self.document.preview_pending
            or self.reader.revision_id != self.current_selection.revision_id
        ):
            return
        item = self.campaigns.get_item(self.current_id)
        source = Path(item.source_path)
        if source != self.document.current_path or source.suffix.lower() != ".docx":
            return
        if self.document.word_export.isChecked():
            return
        self.native_attempted = self.current_id
        self.reader.tabs.setTabEnabled(self.reader.tabs.indexOf(self.native_word), True)
        self.reader.tabs.setCurrentWidget(self.native_word)
        self.document.open_button.setEnabled(False)
        self.native_word.start(
            partial(
                self.word_copies.prepare,
                source,
                item.campaign_id,
                item.dal_id,
                item.revision.revision_id,
                item.revision.fingerprint,
            )
        )

    def _native_released(self) -> None:
        if self.findings_panel is not None:
            self.findings_panel.refresh()
        self.reader.tabs.setCurrentWidget(self.reader.preview)
        self.reader.tabs.setTabEnabled(self.reader.tabs.indexOf(self.native_word), False)
        self.document.open_button.setEnabled(
            self.document.job is None and not self.document.preview_pending
        )

    def _native_failed(self) -> None:
        self._native_released()
        status(self.message, self.native_word.message.text(), "error")

    def _can_leave_native_word(self) -> bool:
        if not self.native_word.busy():
            return True
        status(
            self.message,
            "Enregistrez puis fermez le document dans Word, ou détachez-le, avant de continuer.",
            "error",
        )
        self.reader.tabs.setCurrentWidget(self.native_word)
        return False

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if (
            self.escape.isEnabled()
            and event.key() == Qt.Key.Key_Escape
            and event.modifiers() == Qt.KeyboardModifier.NoModifier
        ):
            self.review_layout.restore()
            event.accept()
        else:
            super().keyPressEvent(event)

    def save_source_zoom(self, kind: str, percent: int) -> None:
        self.preferences.write(f"display/{kind}-zoom", str(percent))

    def maximize_panel(self, key: str) -> None:
        self.review_layout.toggle_maximize(key)

    def _select_arrangement(self, index: int) -> None:
        if index >= 0:
            self.review_layout.select(ReviewArrangement(self.arrangement_picker.itemData(index)))

    def update_layout_actions(self) -> None:
        with QSignalBlocker(self.arrangement_picker):
            self.arrangement_picker.setCurrentIndex(
                self.arrangement_picker.findData(self.review_layout.arrangement.value)
            )
        for mode, action in self.arrangement_actions.items():
            action.setChecked(self.review_layout.arrangement == mode)
        active = self.review_layout.maximized
        self.escape.setEnabled(active is not None and self.stack.currentIndex() == 1)
        self.restore_layout_action.setVisible(active is not None)
        buttons = {"document": self.document.maximize_action}
        buttons.update((key, panel.maximize_action) for key, panel in self.sources.items())
        for key, action in buttons.items():
            action.setText("Restaurer la disposition" if key == active else "Maximiser le panneau")

    def change_document_zoom(self, delta: int) -> None:
        self.document_zoom = min(250, max(50, (self.document_zoom or 100) + delta)) if delta else 0
        self.reader.set_zoom(self.document_zoom)
        self.preferences.write("display/document-zoom", str(self.document_zoom))
        label = f"{self.document_zoom} %" if self.document_zoom else "par défaut"
        status(self.message, f"Zoom du document · {label}", "success")

    def set_compact(self, enabled: bool) -> None:
        self.compact_action.setChecked(enabled)
        for bar in (
            self.toolbar,
            self.document.toolbar,
            *(p.toolbar for p in self.sources.values()),
        ):
            bar.set_compact(enabled)

    def toggle_compact(self) -> None:
        enabled = self.compact_action.isChecked()
        self.set_compact(enabled)
        self.preferences.write("display/compact", "true" if enabled else "false")

    def reset_display(self) -> None:
        self.preferences.reset_display()
        self.review_layout.reset()
        self.set_compact(False)
        self.document_zoom = 0
        self.reader.set_zoom(0)
        for panel in self.sources.values():
            panel.set_zoom(100, persist=False)
        status(self.message, "Préférences d’affichage réinitialisées.", "success")

    def _saved_word_findings(
        self, campaign_id: CampaignId, dal_id: DalId
    ) -> list[ReviewFinding]:
        item = next(
            (item for item in self.campaigns.dashboard(campaign_id) if item.dal_id == dal_id),
            None,
        )
        if item is None:
            return []
        revision = DocumentRevisionId(item.revision_id)
        path = self.word_copies.path_for(campaign_id, dal_id, revision)
        if not path.exists():
            return []
        return read_word_comments(path, campaign_id, dal_id, revision)

    def _count_findings(self, campaign_id: CampaignId, dal_id: DalId) -> int | None:
        if self.review_findings is None:
            return None
        try:
            return len(self.review_findings.list_for_dal(campaign_id, dal_id))
        except (PersistenceError, OSError, ValueError):
            return None

    def _reading_key(self) -> str | None:
        selection = self.current_selection
        if (
            selection is None
            or self.reader.revision_id != selection.revision_id
            or self.current_id is None
            or self.document.job is not None
            or self.document.preview_pending
        ):
            return None
        return f"reading/{self.current_id}/{selection.revision_id}"

    def _save_reading_position(self) -> None:
        key = self._reading_key()
        if key is None:
            return
        position = self.reader.reading_position()
        if position is not None:
            mode, value = position
            self.preferences.write(key, f"{mode}:{value}")

    def _restore_reading_position(self) -> None:
        key = self._reading_key()
        if key is None:
            return
        mode, _, raw = self.preferences.text(key).partition(":")
        if raw.isdecimal() and len(raw) <= 10:
            self.reader.restore_reading_position(mode, int(raw))

    def toggle_findings(self) -> None:
        if self.findings_dock is not None:
            if not self.findings_dock.isVisible() and self.findings_panel is not None:
                self.findings_panel.refresh()
            self.findings_dock.setVisible(not self.findings_dock.isVisible())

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
        if not self._can_leave_native_word():
            return
        if self.document.job is not None or self.document.preview_pending:
            self.pending_item = item_id
            status(self.message, "Ouverture du DAL demandé dès la fin du chargement…")
            return
        self._save_reading_position()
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
        self.native_attempted = None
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
        self.navigation_label.setToolTip(self.navigation_label.text())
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
        if not self._can_leave_native_word():
            return
        self._save_reading_position()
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
        if self.current_id is None or not self._can_leave_native_word():
            return
        item = self.campaigns.set_status(self.current_id, True)
        self._update_actions(item.status)
        self.open_next_todo()
        self.home.refresh_table()

    def reopen_current(self) -> None:
        if self.current_id is not None and self._can_leave_native_word():
            self.campaigns.set_status(self.current_id, False)
            self.open_item(self.current_id)
            self.home.refresh_table()

    def _update_actions(self, state: ReviewStatus | None = None) -> None:
        active = self.current_id is not None
        items = self._items() if active else ()
        index = next((i for i, item in enumerate(items) if item.item_id == self.current_id), -1)
        self.previous_button.setEnabled(index > 0)
        self.next_button.setEnabled(0 <= index < len(items) - 1)
        if index >= 0:
            label = "Terminé" if state is ReviewStatus.DONE else "En cours"
            self.toolbar.title.setText(f"DAL {index + 1}/{len(items)} · {label}")
            self.toolbar.title.setToolTip(self.toolbar.title.text())
        else:
            self.toolbar.title.setText("Navigation")
        self.next_open_button.setEnabled(active)
        self.finish_button.setEnabled(active and state is not ReviewStatus.DONE)
        self.reopen_button.setEnabled(active and state is ReviewStatus.DONE)
        self.export_campaign_button.setEnabled(self.current_campaign is not None)
        self.findings_action.setEnabled(active and self.findings_dock is not None)

    def attach_review_findings(self, campaign_id: CampaignId, dal_id: DalId) -> None:
        if self.review_findings is None:
            return
        was_open = self.findings_dock is not None and self.findings_dock.isVisible()
        if self.findings_panel is not None:
            self.reader.revision_changed.disconnect(self.findings_panel.refresh)
            self.reader.text.selectionChanged.disconnect(self.findings_panel.refresh_action_state)
        if self.findings_dock is not None:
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
        self.findings_panel = panel
        self.findings_dock = dock
        panel.count_changed.connect(self._update_findings_count)
        self._update_findings_count(len(panel.findings))
        dock.setVisible(was_open)

    def _update_findings_count(self, count: int) -> None:
        self.findings_action.setText(f"Remarques ({count})")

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
        try:
            stale_count = sum(
                finding.anchor is not None
                and finding.revision_id != DocumentRevisionId(item.revision_id)
                for item in items
                for finding in self.review_findings.list_for_dal(campaign_id, item.dal_id)
            )
        except (PersistenceError, OSError, ValueError):
            status(
                self.message,
                "Impossible de lire toutes les remarques. "
                "Enregistrez puis fermez Word et réessayez.",
                "error",
            )
            return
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
        except (OSError, ValueError, PersistenceError) as error:
            status(
                self.message,
                f"Les fiches de lecture n’ont pas pu être créées : {error}",
                "error",
            )

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._can_leave_native_word():
            event.ignore()
            return
        if self.document.job is not None:
            status(self.message, "Attendez la fin de l’ouverture du document.", "error")
            event.ignore()
        else:
            self._save_reading_position()
            if not self.preferences.sync():
                status(
                    self.message, "Impossible d’enregistrer les préférences d’affichage.", "error"
                )
            super().closeEvent(event)
