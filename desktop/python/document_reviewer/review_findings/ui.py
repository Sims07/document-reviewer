"""Compact Qt panel for findings; the shell supplies public campaign/DAL identifiers."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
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

from ..design_system import heading, status
from ..review_campaign.api import CampaignId, DalId
from ..review_workspace.api import DocumentRevisionId
from .application import (
    FindingNotFoundError,
    build_reading_sheet,
)
from .domain import (
    AnchorState,
    DocumentAnchor,
    FindingPriority,
    PageProvenance,
    ReviewFinding,
    export_order,
)
from .ports import ExportWriter, ReviewFindingService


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
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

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
    def __init__(
        self,
        service: ReviewFindingService,
        writer: ExportWriter,
        *,
        campaign_id: CampaignId,
        dal_id: DalId,
        revision: Callable[[], DocumentRevisionId | None],
        selected_anchor: Callable[[], DocumentAnchor | None],
        navigate: Callable[[DocumentAnchor], bool],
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
        self.add_button = QPushButton("Ajouter une remarque")
        self.edit_button = QPushButton("Modifier")
        self.delete_button = QPushButton("Supprimer")
        self.navigate_button = QPushButton("Retrouver le passage")
        self.reassociate_button = QPushButton("Réassocier au passage sélectionné")
        self.export_button = QPushButton("Exporter la FDL…")
        self.profile_button = QPushButton("Relecteur…")
        self.bo_fo = QLineEdit()
        self.bo_fo.setAccessibleName("BO / FO pour la fiche de lecture")
        self.version = QLineEdit()
        self.version.setAccessibleName("Version du DAL pour la fiche de lecture")
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.priority_filter)
        actions = QHBoxLayout()
        for button in (
            self.add_button,
            self.edit_button,
            self.delete_button,
            self.navigate_button,
            self.reassociate_button,
            self.profile_button,
            self.export_button,
        ):
            actions.addWidget(button)
        metadata = QHBoxLayout()
        metadata.addWidget(QLabel("BO / FO"))
        metadata.addWidget(self.bo_fo)
        metadata.addWidget(QLabel("Version du DAL"))
        metadata.addWidget(self.version)
        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addLayout(filters)
        layout.addLayout(metadata)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.status)
        layout.addLayout(actions)
        self.add_button.clicked.connect(self.add_finding)
        self.edit_button.clicked.connect(self.edit_finding)
        self.delete_button.clicked.connect(self.delete_finding)
        self.navigate_button.clicked.connect(self.navigate_to_selected)
        self.reassociate_button.clicked.connect(self.reassociate_selected)
        self.profile_button.clicked.connect(self.edit_profile)
        self.export_button.clicked.connect(self.export_fdl)
        self.search.textChanged.connect(self.refresh_table)
        self.priority_filter.currentIndexChanged.connect(self.refresh_table)
        self.table.itemSelectionChanged.connect(self._sync_actions)
        self.refresh()

    def refresh(self) -> None:
        self.findings = self.service.list_for_dal(self.campaign_id, self.dal_id)
        self.heading.setText(f"Remarques ({len(self.findings)})")
        self.refresh_table()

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
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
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
            self.refresh()
            status(self.status, "Remarque enregistrée localement.", "success")
        except (ValueError, OSError) as error:
            status(self.status, str(error), "error")

    def edit_finding(self) -> None:
        finding = self._selected_finding()
        revision = self.revision()
        if finding is None or revision is None:
            return
        selected = self.selected_anchor() if finding.revision_id != revision else finding.anchor
        if finding.anchor is not None and finding.revision_id != revision and selected is None:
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
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            text, priority, jira, anchor, reviewer = dialog.values()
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
            self.refresh()
            status(self.status, "Remarque mise à jour localement.", "success")
        except (ValueError, OSError, FindingNotFoundError) as error:
            status(self.status, str(error), "error")

    def delete_finding(self) -> None:
        finding = self._selected_finding()
        if finding is None:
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
        if finding is None or finding.anchor is None:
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
        except (OSError, ValueError) as error:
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
        self.edit_button.setEnabled(finding is not None)
        self.delete_button.setEnabled(finding is not None)
        self.navigate_button.setEnabled(
            finding is not None
            and finding.anchor is not None
            and (finding.anchor.location is not None or finding.anchor.logical_position is not None)
            and not stale
        )
        self.reassociate_button.setEnabled(stale and self.selected_anchor() is not None)
