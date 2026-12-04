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
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..design_system import heading, primary_button, status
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
from .ports import ExportWriter, PersistenceError, ReviewFindingService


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
        form.addRow("Relecteur", self.reviewer)
        form.addRow("Priorité", self.priority)
        form.addRow("Référence JIRA", self.jira)
        form.addRow("Page", self.page)
        form.addRow("Paragraphe", self.paragraph)
        form.addRow("Extrait sélectionné", self.excerpt)
        form.addRow("Remarque", self.comment)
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
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.writer = writer
        self.campaign_id = campaign_id
        self.dal_id = dal_id
        self.revision = revision
        self.selected_anchor = selected_anchor
        self.navigate = navigate
        self.source_path = source_path
        self.findings: list[ReviewFinding] = []
        self.heading = heading("Remarques (0)")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher dans les remarques…")
        self.search.setAccessibleName("Rechercher une remarque")
        self.priority_filter = QComboBox()
        self.priority_filter.addItem("Toutes les priorités", None)
        for priority in FindingPriority:
            self.priority_filter.addItem(priority.value, priority)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Page / paragraphe", "Priorité", "Extrait", "Remarque"]
        )
        self.table.setAccessibleName("Liste des remarques architecturales")
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.status = QLabel()
        self.add_button = primary_button("Ajouter une remarque")
        self.edit_button = QPushButton("Modifier")
        self.delete_button = QPushButton("Supprimer")
        self.navigate_button = QPushButton("Retrouver le passage")
        self.reassociate_button = QPushButton("Réassocier le passage")
        self.reassociate_button.setToolTip("Réassocier au passage sélectionné")
        self.export_button = QPushButton("Exporter la FDL…")
        self.refresh_button = QPushButton("Actualiser les commentaires Word enregistrés")
        self.profile_button = QPushButton("Relecteur…")
        self.bo_fo = QLineEdit()
        self.bo_fo.setAccessibleName("BO / FO pour la fiche de lecture")
        self.version = QLineEdit()
        self.version.setAccessibleName("Version du DAL pour la fiche de lecture")
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.priority_filter)
        editing = QHBoxLayout()
        editing.addWidget(self.edit_button)
        editing.addWidget(self.delete_button)
        export = QHBoxLayout()
        export.addWidget(self.profile_button)
        export.addWidget(self.export_button)
        metadata = QFormLayout()
        metadata.addRow("BO / FO", self.bo_fo)
        metadata.addRow("Version du DAL", self.version)
        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addWidget(self.add_button)
        word_hint = QLabel(
            "Word : Ctrl+S puis actualiser. Seule la copie de la révision courante est incluse ; "
            "les anciennes copies restent conservées localement."
        )
        word_hint.setWordWrap(True)
        layout.addWidget(word_hint)
        layout.addWidget(self.refresh_button)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        layout.addLayout(editing)
        layout.addWidget(self.navigate_button)
        layout.addWidget(self.reassociate_button)
        layout.addLayout(metadata)
        layout.addLayout(export)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.add_button.clicked.connect(self.add_finding)
        self.edit_button.clicked.connect(self.edit_finding)
        self.delete_button.clicked.connect(self.delete_finding)
        self.navigate_button.clicked.connect(self.navigate_to_selected)
        self.reassociate_button.clicked.connect(self.reassociate_selected)
        self.profile_button.clicked.connect(self.edit_profile)
        self.export_button.clicked.connect(self.export_fdl)
        self.refresh_button.clicked.connect(self.refresh)
        self.search.textChanged.connect(self.refresh_table)
        self.priority_filter.currentIndexChanged.connect(self.refresh_table)
        self.table.itemSelectionChanged.connect(self._sync_actions)
        self.refresh()

    def refresh(self) -> bool:
        selected = self._selected_finding()
        selected_id = selected.id if selected is not None else None
        try:
            self.findings = self.service.list_for_dal(self.campaign_id, self.dal_id)
        except (PersistenceError, OSError, ValueError):
            self.heading.setText("Remarques — lecture incomplète")
            self.export_button.setEnabled(False)
            status(
                self.status,
                "Lecture impossible. Enregistrez puis fermez Word, et actualisez les remarques.",
                "error",
            )
            return False
        self.heading.setText(f"Remarques ({len(self.findings)})")
        self.export_button.setEnabled(True)
        self.refresh_table()
        if selected_id is not None:
            for row in range(self.table.rowCount()):
                cell = self.table.item(row, 0)
                if cell is not None and cell.data(Qt.ItemDataRole.UserRole) == selected_id:
                    self.table.selectRow(row)
                    break
        self.count_changed.emit(len(self.findings))
        return True

    def refresh_action_state(self) -> None:
        self._sync_actions()

    def refresh_table(self) -> None:
        query = self.search.text().casefold()
        selected_priority = self.priority_filter.currentData()
        self.table.setRowCount(0)
        for finding in sorted(self.findings, key=export_order):
            if selected_priority is not None and finding.priority != selected_priority:
                continue
            search_text = " ".join(
                (
                    finding.text,
                    finding.anchor.excerpt if finding.anchor and finding.anchor.excerpt else "",
                    finding.anchor.paragraph if finding.anchor and finding.anchor.paragraph else "",
                    finding.jira_reference or "",
                    finding.reviewer.name,
                )
            ).casefold()
            if query and query not in search_text:
                continue
            anchor = finding.anchor
            page = str(anchor.page_number) if anchor and anchor.page_number is not None else "—"
            current_revision = self.revision()
            if anchor is None:
                page = "Remarque générale"
            elif current_revision is None:
                page = "Ancrage indisponible"
            elif anchor.revision_id != current_revision:
                page += " (à vérifier)"
            elif anchor.page_number is None and anchor.logical_position is not None:
                page = "Position dans le texte"
            elif anchor.page_number is None:
                page = "Localisation indisponible"
            if anchor and anchor.provenance is not None:
                labels = {
                    PageProvenance.WORD: " (Word)",
                    PageProvenance.PDF: " (PDF)",
                    PageProvenance.MANUAL: " (saisie)",
                    PageProvenance.ESTIMATED: " (estimée)",
                }
                page += labels[anchor.provenance]
            if anchor and anchor.paragraph:
                page += f" / {anchor.paragraph}"
            if finding.origin is FindingOrigin.WORD:
                page = f"Word · {page}"
            excerpt = anchor.excerpt if anchor and anchor.excerpt else ""
            cells = (
                page,
                finding.priority.value if finding.priority else "",
                excerpt,
                finding.text,
            )
            row_index = self.table.rowCount()
            self.table.insertRow(row_index)
            for column, value in enumerate(cells):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, finding.id)
                item.setToolTip(value)
                self.table.setItem(row_index, column, item)
        self._sync_actions()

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

    def navigate_to_selected(self) -> None:
        finding = self._selected_finding()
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
        if not self.refresh():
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
        source_filename = source_path.name
        inferred = build_reading_sheet([], source_filename=source_filename).metadata
        if not self.bo_fo.text():
            self.bo_fo.setText(inferred.bo_fo)
        if not self.version.text():
            self.version.setText(inferred.dal_version)
        proposed = str(source_path.with_name(f"{source_path.stem}-FDL.xlsx"))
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
        try:
            self.service.export_dal(
                campaign_id=self.campaign_id,
                dal_id=self.dal_id,
                source_filename=source_filename,
                destination=destination,
                writer=self.writer,
                overwrite=overwrite,
                bo_fo_override=self.bo_fo.text(),
                version_override=self.version.text(),
            )
            status(self.status, "Fiche de lecture générée et vérifiée.", "success")
        except (OSError, ValueError, PersistenceError) as error:
            status(self.status, f"La fiche de lecture n’a pas pu être créée : {error}", "error")

    def _selected_finding(self) -> ReviewFinding | None:
        items = self.table.selectedItems()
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
        self.edit_button.setEnabled(editable)
        self.delete_button.setEnabled(editable)
        self.navigate_button.setEnabled(
            finding is not None
            and self.navigate is not None
            and editable
            and finding.anchor is not None
            and (finding.anchor.location is not None or finding.anchor.logical_position is not None)
            and not stale
        )
        self.reassociate_button.setEnabled(
            editable and stale and self.selected_anchor() is not None
        )
