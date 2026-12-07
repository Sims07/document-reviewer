"""Compact Qt panel for findings; the shell supplies public campaign/DAL identifiers."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..design_system import (
    CompactToolbar,
    OperationCover,
    ReadingList,
    ReviewFeedback,
    ToolbarGlyph,
    VisualState,
    dashboard_hint,
    primary_button,
    status,
)
from ..operation_ui import OperationRunner
from ..review_campaign.api import CampaignId, DalId
from ..review_workspace.api import DocumentRevisionId
from .application import (
    FindingNotFoundError,
    build_reading_sheet,
)
from .domain import (
    AnchorState,
    DocumentAnchor,
    FindingOrigin,
    FindingPriority,
    PageProvenance,
    ReviewFinding,
    export_order,
)
from .ports import (
    ExportWriter,
    PartialWordComments,
    PartialWordSnapshot,
    PersistenceError,
    ReviewFindingService,
    WordCommentsError,
    WordCommentsErrorCode,
)

_WORD_READ_HELP = {
    WordCommentsErrorCode.ACCESS: (
        "Fichier Word inaccessible. Attendez la fin de l’enregistrement puis actualisez. "
        "Vérifiez que le DAL est accessible sur ce poste."
    ),
    WordCommentsErrorCode.SIZE: "Document ou composant Word trop volumineux pour la lecture.",
    WordCommentsErrorCode.PACKAGE: (
        "Le fichier ne peut pas être lu comme un DOCX complet. "
        "Attendez la fin de l’enregistrement puis actualisez."
    ),
    WordCommentsErrorCode.FORMAT: "Structure des commentaires Word non reconnue ou incomplète.",
    WordCommentsErrorCode.METADATA: "Identité ou contenu d’un commentaire Word non reconnu.",
}


class FindingEditorDialog(QDialog):
    def __init__(
        self,
        parent: QWidget,
        *,
        revision_id: DocumentRevisionId,
        anchor: DocumentAnchor | None,
        finding: ReviewFinding | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Remarque architecturale")
        self.revision_id = revision_id
        self.selected_anchor = anchor
        self.reviewer = QLineEdit(finding.reviewer.name if finding else "")
        self.priority = QComboBox()
        self.priority.addItem("Aucune priorité", None)
        for value in FindingPriority:
            self.priority.addItem(value.value, value)
        self.jira = QLineEdit(finding.jira_reference if finding and finding.jira_reference else "")
        self.page = QLineEdit()
        self.page.setPlaceholderText("Page si connue")
        self.paragraph = QLineEdit()
        self.excerpt = QLabel()
        self.excerpt.setWordWrap(True)
        self.excerpt.setTextFormat(Qt.TextFormat.PlainText)
        self.comment = QTextEdit()
        self.comment.setAccessibleName("Texte de la remarque")
        if finding is not None:
            self.comment.setPlainText(finding.text)
            if finding.priority is not None:
                index = self.priority.findData(finding.priority)
                self.priority.setCurrentIndex(index)
            if finding.anchor is not None:
                anchor = finding.anchor
                self.selected_anchor = anchor
                if anchor.page_number is not None:
                    self.page.setText(str(anchor.page_number))
                self.paragraph.setText(anchor.paragraph or "")
                self.excerpt.setText(anchor.excerpt or "")
        elif anchor is not None:
            if anchor.page_number is not None:
                self.page.setText(str(anchor.page_number))
            self.excerpt.setText(anchor.excerpt or "")

        form = QFormLayout()
        form.addRow("Remarque", self.comment)
        form.addRow("Priorité", self.priority)
        form.addRow("Relecteur", self.reviewer)
        form.addRow("Référence JIRA", self.jira)
        form.addRow("Page", self.page)
        form.addRow("Paragraphe", self.paragraph)
        form.addRow("Extrait sélectionné", self.excerpt)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.validation_error = QLabel()
        self.validation_error.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.validation_error)
        layout.addWidget(buttons)
        self.comment.setFocus()

    def accept(self) -> None:
        try:
            text, _, _, _, reviewer = self.values()
            if not text.strip() or not reviewer:
                raise ValueError("Renseignez le relecteur et le texte de la remarque.")
        except ValueError as error:
            status(self.validation_error, str(error), "error")
            return
        super().accept()

    def values(self) -> tuple[str, FindingPriority | None, str | None, DocumentAnchor | None, str]:
        raw_page = self.page.text().strip()
        page = int(raw_page) if raw_page else None
        if page is not None and page < 1:
            raise ValueError("La page doit être supérieure ou égale à 1.")
        selected = self.selected_anchor
        explicit_page = page
        provenance = None
        if (
            selected is not None
            and selected.location is not None
            and page == selected.location.page
        ):
            explicit_page = None
        elif page is not None:
            provenance = PageProvenance.MANUAL
        anchor = None
        if selected is not None or page is not None or self.paragraph.text().strip():
            anchor = DocumentAnchor(
                revision_id=self.revision_id,
                location=selected.location if selected is not None else None,
                page=explicit_page,
                page_provenance=provenance,
                paragraph=self.paragraph.text().strip() or None,
                excerpt=selected.excerpt if selected is not None else None,
                logical_position=selected.logical_position if selected is not None else None,
            )
        return (
            self.comment.toPlainText(),
            self.priority.currentData(),
            self.jira.text().strip() or None,
            anchor,
            self.reviewer.text().strip(),
        )


class ReviewFindingsPanel(QWidget):
    count_changed = Signal(int)

    def __init__(
        self,
        service: ReviewFindingService,
        writer: ExportWriter,
        *,
        campaign_id: CampaignId,
        dal_id: DalId,
        revision: Callable[[], DocumentRevisionId | None],
        selected_anchor: Callable[[], DocumentAnchor | None],
        navigate: Callable[[DocumentAnchor], bool] | None,
        source_path: Callable[[], Path | None],
        navigate_word: Callable[[ReviewFinding, Callable[[str], None]], None] | None = None,
        refresh_document_revision: Callable[[], bool] | None = None,
        operations: OperationRunner | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.operations = operations or OperationRunner(OperationCover(self))
        self.writer = writer
        self.campaign_id = campaign_id
        self.dal_id = dal_id
        self.revision = revision
        self.selected_anchor = selected_anchor
        self.navigate = navigate
        self.navigate_word = navigate_word
        self.refresh_document_revision = refresh_document_revision
        self.source_path = source_path
        self.findings: list[ReviewFinding] = []
        self._read_complete = False
        self._partial_read: PartialWordSnapshot | None = None
        toolbar = CompactToolbar("", actions_label="Actions des remarques", review=True)
        self.heading = toolbar.title
        self.add_button = toolbar.command(
            "Ajouter une remarque",
            self.add_finding,
            "Ajouter",
            glyph=ToolbarGlyph.ADD,
            emphasis=True,
        )
        self.refresh_button = toolbar.command(
            "Actualiser les commentaires Word",
            self.refresh_word_comments,
            glyph=ToolbarGlyph.RELOAD,
            tooltip="Actualiser les commentaires Word après avoir enregistré le DAL (Ctrl+S)",
        )
        self.export_button = primary_button("Exporter la fiche Excel…")
        self.export_button.setToolTip("Exporter la fiche de lecture du DAL au format Excel (.xlsx)")
        self.export_button.clicked.connect(self.export_fdl)
        self.export_options = toolbar.command("Options de la fiche de lecture…", self.edit_export)
        self.profile_button = toolbar.command("Profil du relecteur…", self.edit_profile)
        self.search = QLineEdit()
        self.search.setProperty("dashboardControl", True)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(55)
        self.search.setPlaceholderText("Chercher…")
        self.search.setAccessibleName("Rechercher une remarque")
        self.priority_filter = QComboBox()
        self.priority_filter.setProperty("dashboardControl", True)
        self.priority_filter.setAccessibleName("Filtrer par priorité")
        self.priority_filter.addItem("Toutes priorités", None)
        for priority in FindingPriority:
            self.priority_filter.addItem(priority.value, priority)
        filters = QHBoxLayout()
        filters.setSpacing(6)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.priority_filter)
        self.list = ReadingList()
        self.list.setAccessibleName("Liste des remarques architecturales")
        self.empty = dashboard_hint()
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)

        self.selection_toolbar = CompactToolbar(
            "Sélection",
            actions_label="Actions de la remarque sélectionnée",
            review=True,
            hide_empty_menu=True,
        )
        self.details_button = self.selection_toolbar.command(
            "Voir le détail de la remarque",
            self.inspect_selected,
            "Détail",
            glyph=ToolbarGlyph.NOTES,
        )
        self.navigate_button = self.selection_toolbar.command(
            "Retrouver le passage",
            self.navigate_to_selected,
            "Passage",
            glyph=ToolbarGlyph.ADDRESS,
        )
        self.edit_button = self.selection_toolbar.command("Modifier", self.edit_finding)
        self.reassociate_button = self.selection_toolbar.command(
            "Réassocier au passage sélectionné",
            self.reassociate_selected,
        )
        self.delete_button = self.selection_toolbar.command("Supprimer", self.delete_finding)
        self.bo_fo_override = ""
        self.version_override = ""
        self.status = ReviewFeedback("")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(toolbar)
        layout.addLayout(filters)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.empty, 1)
        layout.addWidget(self.selection_toolbar)
        layout.addWidget(self.export_button, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.status)
        self.search.textChanged.connect(self.refresh_table)
        self.priority_filter.currentIndexChanged.connect(self.refresh_table)
        self.list.itemSelectionChanged.connect(self._sync_actions)
        self.list.itemClicked.connect(lambda _item: self._word_passage_clicked())
        self.list.itemActivated.connect(lambda _item: self._activate_selected())
        self.refresh()

    def refresh(self) -> bool:
        try:
            self.findings = self.service.list_for_dal(self.campaign_id, self.dal_id)
        except PartialWordComments as error:
            self.findings = list(error.findings)
            self._read_complete = False
            self._partial_read = error.snapshot
            self._sync_export_action()
            self.refresh_table()
            self.count_changed.emit(len(self.findings))
            status(self.status, self._partial_summary(error.snapshot), "warning")
            return False
        except WordCommentsError as error:
            return self._reading_failed(f"{_WORD_READ_HELP[error.code]} ({error.code})")
        except (PersistenceError, OSError, ValueError):
            return self._reading_failed("Lecture impossible. Actualisez les remarques.")
        self._read_complete = True
        self._partial_read = None
        self._sync_export_action()
        self.refresh_table()
        self.count_changed.emit(len(self.findings))
        return True

    def _reading_failed(self, message: str) -> bool:
        self._read_complete = False
        self._partial_read = None
        self.heading.setText("Lecture incomplète")
        self.heading.setAccessibleName("Lecture incomplète")
        self._sync_export_action()
        self._sync_actions()
        status(self.status, message, "error")
        return False

    @staticmethod
    def _partial_summary(partial: PartialWordSnapshot) -> str:
        return (
            f"Remarques lisibles : {len(partial.findings)}. "
            f"Commentaires Word non lus : {partial.skipped}. (DOCX-METADATA)"
        )

    def _sync_export_action(self) -> None:
        partial = self._partial_read
        self.export_button.setEnabled(self._read_complete or bool(partial and partial.findings))
        self.export_button.setText(
            "Exporter la fiche partielle…" if partial is not None else "Exporter la fiche Excel…"
        )
        self.export_button.setToolTip(
            "Exporter les remarques lisibles au format Excel, avec les exclusions signalées."
            if partial is not None
            else "Exporter la fiche de lecture du DAL au format Excel (.xlsx)"
        )

    def refresh_word_comments(self) -> None:
        if self.refresh_document_revision is not None and not self.refresh_document_revision():
            self._reading_failed(
                "Impossible de relire la version enregistrée du DAL. "
                "Attendez la fin de l’enregistrement puis actualisez. (DOCX-REVISION)"
            )
            return
        if self.refresh():
            count = sum(finding.origin is FindingOrigin.WORD for finding in self.findings)
            status(
                self.status,
                f"Commentaires Word actualisés ({count}). Seuls les commentaires enregistrés "
                "de la révision actuelle sont affichés.",
                "success",
            )

    def refresh_action_state(self) -> None:
        self._sync_actions()

    def refresh_table(self) -> None:
        selected = self.list.selectedItems()
        selected_id = selected[0].data(Qt.ItemDataRole.UserRole) if selected else None
        query = self.search.text().strip().casefold()
        selected_priority = self.priority_filter.currentData()
        self.list.clear()
        for finding in sorted(self.findings, key=export_order):
            if selected_priority is not None and finding.priority != selected_priority:
                continue
            anchor = finding.anchor
            search_text = " ".join(
                (
                    finding.text,
                    anchor.excerpt if anchor and anchor.excerpt else "",
                    anchor.paragraph if anchor and anchor.paragraph else "",
                    finding.jira_reference or "",
                    finding.reviewer.name,
                )
            ).casefold()
            if query and query not in search_text:
                continue
            origin = "Word" if finding.origin is FindingOrigin.WORD else "Locale"
            priority = f"Priorité {finding.priority.value}" if finding.priority else ""
            metadata = " · ".join(filter(None, (priority, origin, self._location_label(finding))))
            state = (
                VisualState.WARNING
                if finding.priority in {FindingPriority.P0, FindingPriority.P1}
                else (
                    VisualState.PROGRESS
                    if finding.origin is FindingOrigin.WORD
                    else VisualState.PENDING
                )
            )
            item = self.list.append_reading(finding.text, metadata, state)
            item.setData(Qt.ItemDataRole.UserRole, finding.id)
            if finding.id == selected_id:
                self.list.setCurrentItem(item)
        visible_count = self.list.count()
        filtered = bool(query) or selected_priority is not None
        if self._partial_read is not None:
            title = f"Lecture partielle · Non lus : {self._partial_read.skipped}"
            self.heading.setText(title)
            self.heading.setAccessibleName(title)
        elif not self._read_complete:
            self.heading.setText("Lecture incomplète")
            self.heading.setAccessibleName("Lecture incomplète")
        else:
            self.heading.setText(
                f"{visible_count} / {len(self.findings)}"
                if filtered
                else f"{visible_count} au total"
            )
            self.heading.setAccessibleName(
                f"{visible_count} remarque(s) affichée(s) sur {len(self.findings)}"
            )
        self.empty.setText(
            "Aucune remarque ne correspond aux filtres."
            if filtered
            else "Aucune remarque pour ce DAL. Ajoutez-en une ou actualisez les commentaires Word."
        )
        self.empty.setVisible(not visible_count)
        self.list.setVisible(bool(visible_count))
        self._sync_actions()

    def _location_label(self, finding: ReviewFinding) -> str:
        anchor = finding.anchor
        if anchor is None:
            return "Remarque générale"
        current_revision = self.revision()
        if current_revision is None:
            return "Ancrage indisponible"
        if anchor.page_number is not None:
            text = f"Page {anchor.page_number}"
        elif anchor.logical_position is not None:
            text = "Position dans le texte"
        else:
            text = "Localisation indisponible"
        if anchor.revision_id != current_revision:
            text += " (à vérifier)"
        if anchor.provenance is not None:
            sources = {
                PageProvenance.WORD: "Word",
                PageProvenance.PDF: "PDF",
                PageProvenance.MANUAL: "saisie",
                PageProvenance.ESTIMATED: "estimée",
            }
            text += f" ({sources[anchor.provenance]})"
        if anchor.paragraph:
            text += f" / {anchor.paragraph}"
        return text

    def inspect_selected(self) -> None:
        finding = self._selected_finding()
        if finding is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Détail de la remarque")
        body = QTextEdit()
        body.setReadOnly(True)
        body.setPlainText(finding.text)
        body.setAccessibleName("Texte de la remarque")
        origin = "Commentaire Word" if finding.origin is FindingOrigin.WORD else "Remarque locale"
        metadata = dashboard_hint(f"{origin} · {self._location_label(finding)}")
        metadata.setWordWrap(True)
        layout = QVBoxLayout(dialog)
        layout.addWidget(metadata)
        layout.addWidget(body, 1)
        form = QFormLayout()
        for label, value in (
            ("Relecteur", finding.reviewer.name),
            ("Priorité", finding.priority.value if finding.priority else ""),
            ("Référence JIRA", finding.jira_reference or ""),
            (
                "Extrait",
                finding.anchor.excerpt if finding.anchor and finding.anchor.excerpt else "",
            ),
        ):
            if value:
                field = dashboard_hint(value)
                field.setWordWrap(True)
                field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                form.addRow(label, field)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.resize(460, 340)
        dialog.exec()

    def edit_export(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Options de la fiche de lecture")
        bo_fo = QLineEdit(self.bo_fo_override)
        version = QLineEdit(self.version_override)
        path = self.source_path()
        if path is not None:
            inferred = build_reading_sheet([], source_filename=path.name).metadata
            bo_fo.setPlaceholderText(inferred.bo_fo)
            version.setPlaceholderText(inferred.dal_version)
        form = QFormLayout(dialog)
        tip = dashboard_hint("Laissez les champs vides pour utiliser le nom du fichier du DAL.")
        tip.setWordWrap(True)
        form.addRow(tip)
        form.addRow("BO / FO", bo_fo)
        form.addRow("Version du DAL", version)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.bo_fo_override = bo_fo.text()
            self.version_override = version.text()

    def add_finding(self) -> None:
        revision = self.revision()
        if revision is None:
            status(self.status, "Ouvrez un DAL pour ajouter une remarque.", "error")
            return
        dialog = FindingEditorDialog(
            self,
            revision_id=revision,
            anchor=self.selected_anchor(),
        )
        dialog.reviewer.setText(self.service.get_reviewer_profile())
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                text, priority, jira, anchor, reviewer = dialog.values()
                self.service.create(
                    campaign_id=self.campaign_id,
                    dal_id=self.dal_id,
                    revision_id=revision,
                    text=text,
                    priority=priority,
                    jira_reference=jira,
                    anchor=anchor,
                    reviewer_name=reviewer,
                )
            except PersistenceError:
                status(dialog.validation_error, "Enregistrement impossible. Réessayez.", "error")
            except (ValueError, OSError) as error:
                status(dialog.validation_error, str(error), "error")
            else:
                self.refresh()
                status(self.status, "Remarque enregistrée localement.", "success")
                return

    def edit_finding(self) -> None:
        finding = self._selected_finding()
        revision = self.revision()
        if finding is None or revision is None or finding.origin is FindingOrigin.WORD:
            return
        selected = self.selected_anchor() if finding.revision_id != revision else finding.anchor
        needs_manual_anchor = (
            self.navigate is None
            and finding.anchor is not None
            and finding.revision_id != revision
            and selected is None
        )
        if (
            finding.anchor is not None
            and finding.revision_id != revision
            and selected is None
            and not needs_manual_anchor
        ):
            status(
                self.status,
                "Sélectionnez le passage de la nouvelle révision avant de modifier cette remarque.",
                "error",
            )
            return
        dialog = FindingEditorDialog(
            self,
            revision_id=revision,
            anchor=selected,
            finding=finding,
        )
        if finding.revision_id != revision:
            dialog.selected_anchor = selected
            dialog.excerpt.setText(selected.excerpt if selected and selected.excerpt else "")
            dialog.page.setText(
                str(selected.page_number) if selected and selected.page_number else ""
            )
            dialog.paragraph.setText(selected.paragraph if selected and selected.paragraph else "")
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                text, priority, jira, anchor, reviewer = dialog.values()
                if needs_manual_anchor and anchor is None:
                    raise ValueError("Indiquez une page ou un passage de la nouvelle révision.")
                self.service.update(
                    self.campaign_id,
                    self.dal_id,
                    finding.id,
                    text=text,
                    priority=priority,
                    jira_reference=jira,
                    anchor=anchor,
                    reviewer_name=reviewer,
                    revision_id=revision,
                )
            except PersistenceError:
                status(dialog.validation_error, "Enregistrement impossible. Réessayez.", "error")
            except (ValueError, OSError, FindingNotFoundError) as error:
                status(dialog.validation_error, str(error), "error")
            else:
                self.refresh()
                status(self.status, "Remarque mise à jour localement.", "success")
                return

    def delete_finding(self) -> None:
        finding = self._selected_finding()
        if finding is None or finding.origin is FindingOrigin.WORD:
            return
        answer = QMessageBox.question(
            self,
            "Supprimer la remarque",
            "Supprimer définitivement cette remarque ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.delete(self.campaign_id, self.dal_id, finding.id)
            self.refresh()
            status(self.status, "Remarque supprimée.", "success")
        except (OSError, FindingNotFoundError) as error:
            status(self.status, str(error), "error")

    def _word_passage_clicked(self) -> None:
        finding = self._selected_finding()
        if finding is not None and finding.origin is FindingOrigin.WORD:
            self._navigate_word_passage(finding)

    def _activate_selected(self) -> None:
        finding = self._selected_finding()
        if self._can_navigate_word(finding):
            self._word_passage_clicked()
        else:
            self.inspect_selected()

    def _can_navigate_word(self, finding: ReviewFinding | None) -> bool:
        return bool(
            (self._read_complete or self._partial_read is not None)
            and self.navigate_word is not None
            and finding is not None
            and finding.origin is FindingOrigin.WORD
            and finding.word_body is not None
            and finding.anchor is not None
            and finding.anchor.excerpt
            and finding.revision_id == self.revision()
        )

    def _navigate_word_passage(self, finding: ReviewFinding) -> None:
        navigate = self.navigate_word
        anchor = finding.anchor
        if navigate is None:
            return
        if not self._can_navigate_word(finding) or anchor is None:
            if not self._read_complete and self._partial_read is None:
                message = "Actualisez les remarques avant de retrouver leur passage."
            elif finding.revision_id != self.revision():
                message = "Cette remarque concerne une autre révision. Actualisez les remarques."
            else:
                message = "Aucun passage précis n’est associé à ce commentaire Word."
            status(self.status, message, "warning")
            return

        def show_result(message: str) -> None:
            if self._selected_finding() == finding:
                partial = self._partial_read
                if message:
                    status(self.status, message, "error")
                elif partial is not None:
                    status(self.status, self._partial_summary(partial), "warning")
                else:
                    status(self.status, "")

        if any(
            other.id != finding.id
            and other.origin is FindingOrigin.WORD
            and other.revision_id == finding.revision_id
            and other.reviewer == finding.reviewer
            and other.word_body is not None
            and other.word_body.strip() == (finding.word_body or "").strip()
            and other.anchor is not None
            and (other.anchor.excerpt or "").strip() == (anchor.excerpt or "").strip()
            for other in self.findings
        ):
            show_result("Plusieurs remarques Word correspondent. Aucun déplacement effectué.")
            return
        navigate(finding, show_result)

    def navigate_to_selected(self) -> None:
        finding = self._selected_finding()
        if finding is not None and finding.origin is FindingOrigin.WORD:
            self._navigate_word_passage(finding)
            return
        revision = self.revision()
        if (
            self.navigate is None
            or finding is None
            or finding.anchor is None
            or finding.origin is FindingOrigin.WORD
        ):
            return
        if revision is None or finding.anchor.state_for(revision) == AnchorState.CHECK_REQUIRED:
            status(
                self.status,
                "Cette remarque concerne une autre révision ; vérifiez son ancrage.",
                "error",
            )
            return
        if not self.navigate(finding.anchor):
            status(self.status, "Le lecteur ne peut pas retrouver cet ancrage.", "error")

    def reassociate_selected(self) -> None:
        finding = self._selected_finding()
        revision = self.revision()
        anchor = self.selected_anchor()
        if finding is not None and finding.origin is FindingOrigin.WORD:
            return
        if finding is None or revision is None or anchor is None:
            status(self.status, "Sélectionnez un passage dans la révision actuelle.", "error")
            return
        if finding.revision_id == revision:
            status(self.status, "Cette remarque concerne déjà la révision affichée.", "error")
            return
        answer = QMessageBox.question(
            self,
            "Réassocier la remarque",
            "Associer explicitement cette remarque au passage sélectionné "
            "dans la nouvelle révision ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.update(
                self.campaign_id,
                self.dal_id,
                finding.id,
                text=finding.text,
                priority=finding.priority,
                jira_reference=finding.jira_reference,
                anchor=anchor,
                reviewer_name=finding.reviewer.name,
                revision_id=revision,
            )
            self.refresh()
            status(self.status, "Remarque réassociée à la révision actuelle.", "success")
        except (ValueError, OSError, FindingNotFoundError) as error:
            status(self.status, str(error), "error")

    def edit_profile(self) -> None:
        name, accepted = QInputDialog.getText(
            self,
            "Profil du relecteur",
            "Nom du relecteur :",
            text=self.service.get_reviewer_profile(),
        )
        if accepted:
            try:
                self.service.set_reviewer_profile(name)
                status(self.status, "Profil du relecteur enregistré localement.", "success")
            except ValueError as error:
                status(self.status, str(error), "error")

    def export_fdl(self) -> None:
        complete = self.refresh()
        partial = self._partial_read
        if not complete and (partial is None or not partial.findings):
            return
        current_revision = self.revision()
        stale = [
            finding
            for finding in self.findings
            if finding.anchor is not None and finding.revision_id != current_revision
        ]
        if stale:
            status(
                self.status,
                f"{len(stale)} ancrage(s) concernent une ancienne révision. "
                "Réassociez-les avant l’export.",
                "error",
            )
            return
        source_path = self.source_path()
        if source_path is None:
            status(self.status, "Ouvrez un DAL avant de générer sa fiche de lecture.", "error")
            return
        if partial is not None:
            answer = QMessageBox.question(
                self,
                "Exporter une fiche partielle ?",
                f"{self._partial_summary(partial)}\n\n"
                "Ces commentaires ne figureront pas dans la fiche. "
                "Le fichier Excel signalera les exclusions.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        source_filename = source_path.name
        suffix = "-FDL-PARTIEL.xlsx" if partial is not None else "-FDL.xlsx"
        proposed = str(source_path.with_name(source_path.stem + suffix))
        destination_name, _ = QFileDialog.getSaveFileName(
            self, "Enregistrer la fiche de lecture", proposed, "Classeur Excel (*.xlsx)"
        )
        if not destination_name:
            return
        destination = Path(destination_name)
        overwrite = False
        if destination.exists():
            answer = QMessageBox.question(
                self,
                "Remplacer le fichier ?",
                "Ce fichier existe déjà. Voulez-vous le remplacer ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            overwrite = True
        service, writer = self.service, self.writer
        campaign_id, dal_id = self.campaign_id, self.dal_id
        bo_fo = self.bo_fo_override
        version = self.version_override.strip() or None

        def write_fdl() -> Path:
            return service.export_dal(
                campaign_id=campaign_id,
                dal_id=dal_id,
                source_filename=source_filename,
                destination=destination,
                writer=writer,
                overwrite=overwrite,
                bo_fo_override=bo_fo,
                version_override=version,
                confirmed_partial=partial,
            )

        def export_complete(_path: Path) -> None:
            message = (
                f"Fiche partielle enregistrée. {self._partial_summary(partial)}"
                if partial is not None
                else "Fiche de lecture générée et vérifiée."
            )
            status(self.status, message, "warning" if partial is not None else "success")

        def export_failed() -> None:
            message = (
                "Export partiel non réalisé. Actualisez les remarques, puis réessayez."
                if partial is not None
                else "Export impossible. Vérifiez le fichier de destination."
            )
            status(self.status, message, "error")

        self.operations.run(
            "Export de la fiche de lecture", write_fdl, export_complete, export_failed
        )

    def _selected_finding(self) -> ReviewFinding | None:
        items = self.list.selectedItems()
        if not items:
            return None
        finding_id = items[0].data(Qt.ItemDataRole.UserRole)
        return next((finding for finding in self.findings if finding.id == finding_id), None)

    def _sync_actions(self) -> None:
        finding = self._selected_finding()
        current_revision = self.revision()
        stale = (
            finding is not None
            and finding.anchor is not None
            and current_revision is not None
            and finding.revision_id != current_revision
        )
        editable = finding is not None and finding.origin is FindingOrigin.MANUAL
        self.selection_toolbar.setVisible(finding is not None)
        self.selection_toolbar.title.setText(
            "Géré dans Word" if finding is not None and not editable else "Sélection"
        )
        self.details_button.setEnabled(finding is not None)
        self.edit_button.setVisible(editable)
        self.delete_button.setVisible(editable)
        self.reassociate_button.setVisible(editable and stale)
        self.edit_button.setEnabled(editable)
        self.delete_button.setEnabled(editable)
        word_passage = self._can_navigate_word(finding)
        self.navigate_button.setVisible(word_passage or (editable and self.navigate is not None))
        self.navigate_button.setEnabled(
            word_passage
            or (
                finding is not None
                and self.navigate is not None
                and editable
                and finding.anchor is not None
                and (
                    finding.anchor.location is not None
                    or finding.anchor.logical_position is not None
                )
                and not stale
            )
        )
        self.reassociate_button.setEnabled(
            editable and stale and self.selected_anchor() is not None
        )
