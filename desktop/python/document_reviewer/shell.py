"""Desktop composition root for campaigns and the three-pane review workspace."""

import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from uuid import UUID
from weakref import ref

from PySide6.QtCore import (
    QEvent,
    QObject,
    QSignalBlocker,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
    Slot,
)
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QKeyEvent,
    QKeySequence,
    QShortcut,
    QWindowStateChangeEvent,
)
from PySide6.QtWidgets import (
    QCheckBox,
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

from .design_system import (
    CompactToolbar,
    OperationCover,
    ReviewFeedback,
    ToolbarGlyph,
    VisualState,
    dashboard_hint,
    dashboard_surface,
    heading,
    status,
)
from .diagnostics import LOG, record_handled_exception
from .operation_ui import OperationRunner
from .review_campaign.adapters import LocalDocumentInspector, SQLiteCampaignStore
from .review_campaign.api import CampaignId, DalId, ReviewItemSummary, ReviewStatus
from .review_campaign.application import CampaignService, MissingDocumentError
from .review_campaign.ui import CampaignHome
from .review_findings.adapters.excel_exporter import OpenpyxlReadingSheetWriter
from .review_findings.adapters.word_comments import read_word_comments
from .review_findings.api import PersistenceError, ReviewFinding
from .review_findings.application import ReviewFindings, campaign_export_targets
from .review_findings.ui import ReviewFindingsPanel
from .review_layout import ReviewArrangement, ReviewLayout
from .review_workspace.adapters import SQLiteReferenceCatalog
from .review_workspace.api import DocumentRevisionId, DocumentSelection
from .review_workspace.browser import create_browser
from .review_workspace.credential_store import WindowsConfluenceCredentialStore
from .review_workspace.ports import ReferenceStorageError
from .review_workspace.source_ui import SourcePanel
from .review_workspace.word_lifecycle import WordCommentAnchor, navigate_word_comment
from .review_workspace.word_native_ui import DetachedWord, NativeWordPane, WordExitJob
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
        if database is None:
            app_data = Path(
                QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.AppLocalDataLocation
                )
            )
            database = app_data / "reviews.sqlite3"
        self.preferences = WorkspacePreferences(database.with_name("review-workspace.ini"))
        self.document = NativeWordPane(self.reopen_word, partial(self.maximize_panel, "document"))
        self.document.open_separately = self.preferences.text("word/window") == "separate"
        self.document.released.connect(self._native_released)
        self.word_job: WordExitJob | None = None
        self.word_callbacks: tuple[Callable[[], None], Callable[[str], None]] | None = None
        store = SQLiteCampaignStore(database)
        self.references = SQLiteReferenceCatalog(database)
        self.campaigns = CampaignService(store, self.references, LocalDocumentInspector())
        if findings is not None:
            findings.word_comments = self._saved_word_findings
        self.operation_cover = OperationCover(self)
        self.operations = OperationRunner(self.operation_cover)
        self.home = CampaignHome(
            self.campaigns,
            self._count_findings if findings is not None else None,
            operations=self.operations,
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
                adr_catalog=self.references if kind == "confluence" else None,
                credential_store=(
                    WindowsConfluenceCredentialStore()
                    if kind == "confluence" and sys.platform == "win32"
                    else None
                ),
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
        self.current_selection: DocumentSelection | None = None
        self.current_campaign: CampaignId | None = None
        self.findings_dock: QDockWidget | None = None
        self.findings_panel: ReviewFindingsPanel | None = None
        self.toolbar = CompactToolbar("Relecture", "Actions de relecture", review=True)
        self.navigation_label = heading("Aucun DAL sélectionné")
        self.navigation_label.setTextFormat(Qt.TextFormat.PlainText)
        self.navigation_label.setProperty("reviewTitle", True)
        self.review_context = dashboard_hint()
        self.review_context.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.navigation_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.back_button = self.toolbar.command(
            "Tableau de bord", self.return_to_campaign, "Retour aux DAL", glyph=ToolbarGlyph.BACK
        )
        self.findings_action = self.toolbar.command(
            "Remarques", self.toggle_findings, follow_label=True, glyph=ToolbarGlyph.NOTES
        )
        self.findings_action.setEnabled(False)
        self.finish_button = self.toolbar.command(
            "Terminer et passer au suivant",
            self.finish_and_next,
            "Terminer et suivant",
            glyph=ToolbarGlyph.DONE,
            emphasis=True,
        )
        self.previous_button = self.toolbar.command(
            "DAL précédent", lambda: self.move_item(-1), glyph=ToolbarGlyph.PREVIOUS
        )
        self.next_button = self.toolbar.command(
            "DAL suivant", lambda: self.move_item(1), glyph=ToolbarGlyph.NEXT
        )
        self.next_open_button = self.toolbar.command("Prochain non terminé", self.open_next_todo)
        self.reopen_button = self.toolbar.command("Rouvrir la relecture", self.reopen_current)
        self.export_campaign_button = self.toolbar.command(
            "Exporter les FDL de la campagne…", self.export_campaign_findings
        )
        self.arrangement_actions: dict[ReviewArrangement, QAction] = {}
        self.arrangement_picker = QComboBox()
        self.arrangement_picker.setAccessibleName("Disposition des panneaux")
        self.arrangement_picker.setProperty("dashboardControl", True)
        self.reopen_separate_word_action = self.toolbar.command(
            "Rouvrir dans Word séparé", self.reopen_word
        )
        for arrangement, label in self.review_layout.all_choices().items():
            action = self.toolbar.command(
                f"Disposition · {label}", partial(self.review_layout.select, arrangement)
            )
            action.setCheckable(True)
            self.arrangement_actions[arrangement] = action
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
        layout.setContentsMargins(8, 8, 8, 6)
        layout.setSpacing(6)
        header = dashboard_surface()
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(8, 5, 8, 5)
        header_layout.setSpacing(4)
        context = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(self.navigation_label)
        titles.addWidget(self.review_context)
        context.addLayout(titles, 1)
        context.addWidget(self.arrangement_picker)
        header_layout.addLayout(context)
        header_layout.addWidget(self.toolbar)
        self.finish_feedback = ReviewFeedback("")
        header_layout.addWidget(self.finish_feedback)
        header_layout.addWidget(self.document.history)
        layout.addWidget(header)
        layout.addWidget(self.review_layout, 1)
        self.stack.addWidget(review_page)
        self.setCentralWidget(self.stack)
        self.message = QLabel()
        self.statusBar().addWidget(self.message, 1)
        if sys.platform == "win32":
            self.word_mode_button = QCheckBox("Word séparé", self)
            self.word_mode_button.setChecked(self.document.open_separately)
            self.word_mode_button.setToolTip(
                "Ouvrir les prochains DAL dans une fenêtre Word séparée, sans intégration."
            )
            self.word_mode_button.toggled.connect(self._set_word_window_mode)
            self.statusBar().addPermanentWidget(self.word_mode_button)
        self._update_actions()
        self._restore_selection()
        self._native_minimize_hook = _install_windows_minimize_hook(self)

    def _set_word_window_mode(self, separate: bool) -> None:
        self.document.open_separately = separate
        self.preferences.write("word/window", "separate" if separate else "embedded")
        if not self.preferences.sync():
            status(self.message, "Impossible de mémoriser le mode Word.", "error")
            return
        if separate and self.document.attached():
            status(
                self.message,
                "Word séparé au prochain DAL. Pour celui-ci, choisissez « Détacher Word ».",
            )
        elif separate:
            status(self.message, "Les prochains DAL s’ouvriront dans une fenêtre Word séparée.")
        else:
            status(self.message, "Intégration Word réactivée pour les prochains DAL.")

    def reopen_word(self) -> None:
        if self.current_id is not None:
            self.open_item(self.current_id)

    def _native_released(self) -> None:
        if self.word_job is not None:
            return
        self._refresh_current_revision()
        if self.findings_panel is not None:
            self.findings_panel.refresh()

    def _refresh_current_revision(self) -> bool:
        if self.current_id is None:
            return True
        try:
            item = self.campaigns.refresh_file(self.current_id)
        except (OSError, ValueError) as error:
            record_handled_exception(error, "workspace_navigation")
            status(self.message, "Impossible de relire le DAL enregistré.", "error")
            return False
        previous = self.current_selection
        self.current_selection = DocumentSelection(
            item.item_id,
            DocumentRevisionId(item.revision.revision_id),
            item.name,
            item.document_version,
        )
        if previous is None or previous.revision_id != self.current_selection.revision_id:
            self.document.history.load(Path(item.source_path))
        self._update_actions(item.status)
        return True

    def _word_exit_target(self) -> DetachedWord | None:
        if self.operations.job is not None:
            raise OSError("Attendez la fin de l’opération en cours.")
        if self.word_job is not None:
            raise OSError("Enregistrement et fermeture du DAL déjà en cours.")
        target = self.document.save_close_target()
        if target is None:
            if self.document.busy():
                raise OSError("Word est en cours d’ouverture. Réessayez quand le DAL est affiché.")
            return None
        if self.current_id is not None:
            source = self.campaigns.get_item(self.current_id).source_path
            if target.path.resolve() != Path(source).resolve():
                raise OSError(
                    "Le DAL ouvert ne correspond pas à celui attendu. Fermez-le dans Word."
                )
        return target

    def _can_leave_native_word(self) -> bool:
        try:
            if self._word_exit_target() is None:
                return True
            self._word_feedback("Word est encore ouvert sur le DAL courant.", "error")
        except (OSError, ValueError) as error:
            self._word_feedback(str(error), "error")
        return False

    def _word_feedback(self, message: str, state: str = "") -> None:
        status(self.finish_feedback, message, state)
        status(self.message, message, state)

    def save_word_before(
        self, continuation: Callable[[], None], blocked: Callable[[str], None] | None = None
    ) -> None:
        def report(reason: str) -> None:
            self._word_feedback(reason, "error")
            if blocked is not None:
                blocked(reason)

        try:
            target = self._word_exit_target()
        except (OSError, ValueError) as error:
            report(str(error))
            return
        if target is None:
            continuation()
        else:
            self._start_word_exit(target, continuation, report)

    def _start_word_exit(
        self,
        target: DetachedWord,
        continuation: Callable[[], None],
        blocked: Callable[[str], None],
    ) -> None:
        job = WordExitJob(target, self)
        self.word_job = job
        self.word_callbacks = (continuation, blocked)
        self.document.set_save_in_progress(True)
        self.finish_button.setEnabled(False)
        self._word_feedback("Enregistrement et fermeture du DAL dans Word…")
        self.operation_cover.start(
            "Enregistrement et fermeture du DAL",
            "Document Reviewer poursuit automatiquement dès que Word a terminé.",
        )
        job.finished.connect(self._word_exit_finished)
        job.start()

        def explain_wait() -> None:
            if self.word_job is job:
                guidance = (
                    "Word n’a pas encore répondu. Si Word affiche une boîte de dialogue, "
                    "ouvrez-la depuis la barre des tâches ou avec Alt+Tab."
                )
                self._word_feedback(guidance)
                self.operation_cover.set_detail(guidance)

        QTimer.singleShot(12000, self, explain_wait)

    @Slot()
    def _word_exit_finished(self) -> None:
        self._confirm_word_exit(remaining_checks=8)

    def _confirm_word_exit(self, remaining_checks: int) -> None:
        job, callbacks = self.word_job, self.word_callbacks
        if job is None or callbacks is None:
            return
        continuation, blocked = callbacks
        self.document.set_save_in_progress(False)
        confirmed = False
        if job.result.closed:
            try:
                confirmed = self.document.confirm_saved_close(job.target)
            except OSError as error:
                record_handled_exception(error, "word_close")
            if not confirmed and remaining_checks > 0:
                # The Word automation model may acknowledge the document close
                # just before Win32 destroys/releases its native frame.
                self.document.set_save_in_progress(True)
                QTimer.singleShot(250, self, partial(self._confirm_word_exit, remaining_checks - 1))
                return

        self.word_job = None
        self.word_callbacks = None
        job.deleteLater()
        try:
            if self.current_id is not None:
                self._update_actions(self.campaigns.get_item(self.current_id).status)
            if not job.result.closed:
                blocked(job.result.message)
            elif not confirmed:
                blocked("Le DAL a été enregistré, mais sa fenêtre Word ne s’est pas libérée.")
            else:
                self._native_released()
                self._word_feedback("")
                continuation()
        finally:
            # Keep the cover during release and navigation, not just during COM.
            if self.word_job is None:
                self.operation_cover.end()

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
        choices = self.review_layout.choices()
        with QSignalBlocker(self.arrangement_picker):
            entries = tuple(
                self.arrangement_picker.itemData(index)
                for index in range(self.arrangement_picker.count())
            )
            if entries != tuple(mode.value for mode in choices):
                self.arrangement_picker.clear()
                for mode, label in choices.items():
                    self.arrangement_picker.addItem(label, mode.value)
            self.arrangement_picker.setCurrentIndex(
                self.arrangement_picker.findData(self.review_layout.arrangement.value)
            )
        for mode, action in self.arrangement_actions.items():
            action.setVisible(mode in choices)
            action.setChecked(self.review_layout.arrangement == mode)
        active = self.review_layout.maximized
        self.escape.setEnabled(active is not None and self.stack.currentIndex() == 1)
        self.restore_layout_action.setVisible(active is not None)
        self.reopen_separate_word_action.setVisible(self.review_layout.word_separate)
        self.toolbar.set_compact(self.toolbar.compact)
        buttons = {"document": self.document.maximize_action}
        buttons.update((key, panel.maximize_action) for key, panel in self.sources.items())
        for key, action in buttons.items():
            action.setText("Restaurer la disposition" if key == active else "Maximiser le panneau")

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
        for panel in self.sources.values():
            panel.set_zoom(100, persist=False)
        status(self.message, "Préférences d’affichage réinitialisées.", "success")

    def _saved_word_findings(self, campaign_id: CampaignId, dal_id: DalId) -> list[ReviewFinding]:
        item = next(
            (item for item in self.campaigns.dashboard(campaign_id) if item.dal_id == dal_id),
            None,
        )
        if item is None:
            return []
        revision = DocumentRevisionId(item.revision_id)
        path = Path(self.campaigns.get_item(item.item_id).source_path)
        return read_word_comments(path, campaign_id, dal_id, revision)

    def _count_findings(self, campaign_id: CampaignId, dal_id: DalId) -> int | None:
        if self.review_findings is None:
            return None
        try:
            return len(self.review_findings.list_for_dal(campaign_id, dal_id))
        except (PersistenceError, OSError, ValueError):
            return None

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
        if item_id is not None and self.home.current_campaign == campaign_id:
            self.home.select_item(item_id)

    def open_item(self, item_id: UUID) -> None:
        if self.current_id is not None and item_id != self.current_id:
            self.save_word_before(partial(self._open_item, item_id))
        else:
            self._open_item(item_id)

    def _open_item(self, item_id: UUID) -> None:
        if not self._can_leave_native_word():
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
            record_handled_exception(error, "workspace_navigation")
            status(self.message, str(error), "error")
            return
        if item.revision.revision_id != previous_revision:
            status(
                self.message,
                "Une nouvelle révision du document a été détectée ; vérifiez de nouveau le DAL.",
                "error",
            )
        self._word_feedback("")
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
        self.navigation_label.setText(item.name)
        self.navigation_label.setToolTip(item.name)
        self.review_context.setText(
            f"{campaign.name if campaign else 'Campagne inconnue'} · "
            f"Version du DAL : {item.document_version or 'non renseignée'}"
        )
        self.review_context.setToolTip(self.review_context.text())
        if self.review_findings is not None:
            self.attach_review_findings(item.campaign_id, item.dal_id, path)
        try:
            megaopex, confluence = self.references.references(item_id)
        except ReferenceStorageError:
            for source in self.sources.values():
                source.clear_item()
            status(self.message, "Impossible de lire les références. Rouvrez ce DAL.", "error")
        else:
            self.sources["megaopex"].select_item(item_id, megaopex)
            self.sources["confluence"].select_version_item(
                item_id, confluence, campaign.version_id if campaign is not None else None
            )
        self.stack.setCurrentIndex(1)
        self._update_actions(item.status)
        self.document.history.load(path)
        if not self.document.open_separately:
            self.review_layout.set_word_separate(False)
        self.document.start(path)
        separate = self.document.opened_separately
        self.review_layout.set_word_separate(separate)
        self.document.history.set_inline(separate)
        if separate and not self.message.text():
            status(self.message, "Word est ouvert à part. Enregistrez le DAL dans Word.")

    def return_to_campaign(self) -> None:
        self.save_word_before(self.show_home)

    def show_home(self) -> None:
        if not self._can_leave_native_word():
            return
        if self.findings_dock is not None:
            self.findings_dock.hide()
        for source in self.sources.values():
            source.clear_item()
        self._word_feedback("")
        self.current_id = None
        self.current_campaign = None
        self.current_selection = None
        self.document.history.load(None)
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
        if self.current_id is not None:
            self.save_word_before(self._finish_saved_item)

    def _finish_saved_item(self) -> None:
        if self.current_id is None:
            return
        has_next = any(
            row.item_id != self.current_id and row.status is not ReviewStatus.DONE
            for row in self._items()
        )
        if has_next and self.document.visible_word_open() is not False:
            self._word_feedback(
                "Fermez les autres documents Word avant de passer au DAL suivant. "
                "Ils n’ont pas été modifiés.",
                "error",
            )
            return
        if not self._refresh_current_revision():
            self._word_feedback(
                "Impossible de relire le DAL enregistré. La relecture reste ouverte.", "error"
            )
            return
        self._word_feedback("")
        item = self.campaigns.set_status(self.current_id, True)
        self._update_actions(item.status)
        self.open_next_todo()
        self.home.refresh_table()

    def reopen_current(self) -> None:
        if self.current_id is not None:
            self.save_word_before(self._reopen_saved_item)

    def _reopen_saved_item(self) -> None:
        if self.current_id is not None:
            self.campaigns.set_status(self.current_id, False)
            self._open_item(self.current_id)
            self.home.refresh_table()

    def _update_actions(self, state: ReviewStatus | None = None) -> None:
        active = self.current_id is not None
        items = self._items() if active else ()
        index = next((i for i, item in enumerate(items) if item.item_id == self.current_id), -1)
        self.previous_button.setEnabled(index > 0)
        self.next_button.setEnabled(0 <= index < len(items) - 1)
        if index >= 0:
            label = "Terminé" if state is ReviewStatus.DONE else "En cours"
            self.toolbar.title.setText(f"DAL {index + 1}/{len(items)}")
            self.toolbar.title.setToolTip(self.toolbar.title.text())
            self.toolbar.set_badge(
                label, VisualState.SUCCESS if state is ReviewStatus.DONE else VisualState.PROGRESS
            )
        else:
            self.toolbar.title.setText("Relecture")
            self.toolbar.set_badge("")
        self.next_open_button.setEnabled(active)
        self.finish_button.setEnabled(
            active and state is not ReviewStatus.DONE and self.word_job is None
        )
        self.reopen_button.setEnabled(active and state is ReviewStatus.DONE)
        self.export_campaign_button.setEnabled(self.current_campaign is not None)
        self.findings_action.setEnabled(active and self.findings_dock is not None)

    def attach_review_findings(
        self, campaign_id: CampaignId, dal_id: DalId, path: Path | None = None
    ) -> None:
        if self.review_findings is None:
            return
        was_open = self.findings_dock is not None and self.findings_dock.isVisible()
        if self.findings_dock is not None:
            self.removeDockWidget(self.findings_dock)
            self.findings_dock.deleteLater()
        panel = ReviewFindingsPanel(
            self.review_findings,
            OpenpyxlReadingSheetWriter(),
            campaign_id=campaign_id,
            dal_id=dal_id,
            revision=lambda: self.current_selection.revision_id if self.current_selection else None,
            selected_anchor=lambda: None,
            navigate=None,
            source_path=lambda: path,
            navigate_word=self._navigate_word_finding,
            refresh_document_revision=self._refresh_current_revision,
            operations=self.operations,
        )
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

    def _navigate_word_finding(
        self, finding: ReviewFinding, completed: Callable[[str], None]
    ) -> None:
        selection = self.current_selection
        word = self.document
        path, handle, owner = word.path, word.handle, word.attached_owner
        excerpt = finding.anchor.excerpt if finding.anchor is not None else None
        if (
            selection is None
            or finding.campaign_id != self.current_campaign
            or finding.revision_id != selection.revision_id
            or not finding.word_body
            or not excerpt
        ):
            completed("Cette remarque ne correspond plus au DAL ouvert.")
            return
        if word.opened_separately:
            completed("Le saut au passage est réservé au panneau Word intégré.")
            return
        if path is None or handle is None or owner is None or self.word_job is not None:
            completed("Ouvrez ce DAL dans le panneau Word pour retrouver le passage.")
            return
        if self.review_layout.maximized not in (None, "document"):
            self.review_layout.restore()
        target = WordCommentAnchor(finding.reviewer.name, finding.word_body, excerpt)
        self.operations.run(
            "Localisation du passage dans Word",
            partial(navigate_word_comment, path, handle, owner, target),
            completed,
            lambda: completed("Word n’a pas pu afficher ce passage."),
        )

    def _update_findings_count(self, count: int) -> None:
        self.findings_action.setText(f"Remarques ({count})")

    def export_campaign_findings(self, selected_campaign: CampaignId | None = None) -> None:
        campaign_id = selected_campaign or self.current_campaign or self.home.current_campaign
        if campaign_id is None or self.review_findings is None:
            status(self.message, "Sélectionnez une campagne avant l’export.", "error")
            return
        campaigns, findings = self.campaigns, self.review_findings

        def verify_campaign() -> tuple[tuple[ReviewItemSummary, ...], int]:
            for item in campaigns.dashboard(campaign_id):
                campaigns.refresh_file(item.item_id)
            items = campaigns.dashboard(campaign_id)
            stale = sum(
                finding.anchor is not None
                and finding.revision_id != DocumentRevisionId(item.revision_id)
                for item in items
                for finding in findings.list_for_dal(campaign_id, item.dal_id)
            )
            return items, stale

        self.operations.run(
            "Vérification des DAL et des remarques",
            verify_campaign,
            lambda result: self._choose_campaign_export(campaign_id, *result),
            lambda: status(
                self.message,
                "Impossible de lire toutes les remarques. "
                "Enregistrez puis fermez Word et réessayez.",
                "error",
            ),
        )

    def _choose_campaign_export(
        self, campaign_id: CampaignId, items: tuple[ReviewItemSummary, ...], stale_count: int
    ) -> None:
        findings = self.review_findings
        if findings is None:
            return
        if not items:
            status(self.message, "Cette campagne ne contient aucun DAL.", "error")
            return
        current = next((item for item in items if item.item_id == self.current_id), None)
        if current is not None:
            self.current_selection = DocumentSelection(
                current.item_id,
                DocumentRevisionId(current.revision_id),
                current.name,
                current.document_version,
            )
            self._update_actions(current.status)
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

        def write_campaign() -> int:
            return len(
                findings.export_campaign(
                    campaign_id=campaign_id,
                    dal_sources=sources,
                    destination_directory=destination,
                    writer=OpenpyxlReadingSheetWriter(),
                    overwrite=overwrite,
                )
            )

        self.operations.run(
            "Export des fiches de lecture",
            write_campaign,
            lambda count: status(self.message, f"{count} fiches de lecture générées.", "success"),
            lambda: status(
                self.message,
                "Export interrompu. Vérifiez le dossier de destination avant de réessayer.",
                "error",
            ),
        )

    def _detach_word_for_minimize(self) -> bool:
        if self.word_job is not None:
            return False
        if self.document.detach(for_minimize=True):
            LOG.info("word_detached_for_minimize")
            return True
        LOG.warning("word_minimize_blocked")
        status(
            self.message, "Réduction annulée. Détachez Word avant de réduire la fenêtre.", "error"
        )
        return False

    def _protect_minimized_window(self, previous: Qt.WindowState) -> None:
        # Some Windows paths (e.g. taskbar/workspace controls) do not send SC_MINIMIZE.
        if self.isMinimized() and self.document.attached() and not self._detach_word_for_minimize():
            self.setWindowState(previous & ~Qt.WindowState.WindowMinimized)

    def _logged_word_state(self) -> str:
        if self.document.attached():
            return "attached"
        if self.document.busy():
            return "opening"
        return "separate_mode" if self.document.open_separately else "inactive"

    def changeEvent(self, event: QEvent) -> None:
        if isinstance(event, QWindowStateChangeEvent):
            was_minimized = bool(event.oldState() & Qt.WindowState.WindowMinimized)
            if was_minimized != self.isMinimized() and hasattr(self, "document"):
                LOG.info(
                    "window_%s word=%s",
                    "minimized" if self.isMinimized() else "restored",
                    self._logged_word_state(),
                )
                if self.isMinimized() and self.document.attached():
                    previous = event.oldState()
                    QTimer.singleShot(0, self, partial(self._protect_minimized_window, previous))
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        source = "qt_spontaneous" if event.spontaneous() else "application"
        LOG.info("window_close_requested word=%s source=%s", self._logged_word_state(), source)
        try:
            target = self._word_exit_target()
        except (OSError, ValueError) as error:
            self._word_feedback(str(error), "error")
            event.ignore()
            return
        if target is not None:
            event.ignore()
            self._start_word_exit(
                target,
                self._close_after_word,
                partial(self._word_feedback, state="error"),
            )
            return
        if not self.preferences.sync():
            status(self.message, "Impossible d’enregistrer les préférences d’affichage.", "error")
        super().closeEvent(event)
        if event.isAccepted():
            LOG.info("window_close_accepted word=%s", self._logged_word_state())

    def _close_after_word(self) -> None:
        self.close()


def _install_windows_minimize_hook(workspace: Workspace) -> object | None:
    """Subclass only our own Win32 window, before the original Qt procedure."""
    if sys.platform != "win32":
        return None
    from ctypes import WINFUNCTYPE, c_size_t, c_ssize_t, windll
    from ctypes.wintypes import BOOL, HWND, LPARAM, UINT, WPARAM

    import win32con

    proc_type = WINFUNCTYPE(c_ssize_t, HWND, UINT, WPARAM, LPARAM, c_size_t, c_size_t)
    controls = windll.comctl32
    install = controls.SetWindowSubclass
    install.argtypes = [HWND, proc_type, c_size_t, c_size_t]
    install.restype = BOOL
    remove = controls.RemoveWindowSubclass
    remove.argtypes = [HWND, proc_type, c_size_t]
    remove.restype = BOOL
    dispatch = controls.DefSubclassProc
    dispatch.argtypes = [HWND, UINT, WPARAM, LPARAM]
    dispatch.restype = c_ssize_t
    owner = ref(workspace)

    def intercept(hwnd: int, message: int, wparam: int, lparam: int, slot: int, data: int) -> int:
        del data
        if message == win32con.WM_NCDESTROY:
            remove(hwnd, hook, slot)
        elif message == win32con.WM_SYSCOMMAND and wparam & 0xFFF0 == win32con.SC_MINIMIZE:
            window = owner()
            if window is not None and window.document.attached():
                if not window._detach_word_for_minimize():
                    return 0
        return int(dispatch(hwnd, message, wparam, lparam))

    hook = proc_type(intercept)
    if not install(int(workspace.winId()), hook, 1, 0):
        LOG.warning("word_minimize_hook_unavailable")
        return None
    # The native callback has no reference count; keep it alive as long as the window.
    return hook
