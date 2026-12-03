from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from PySide6.QtCore import QObject
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from document_reviewer.review_campaign.api import CampaignId, DalId
from document_reviewer.review_findings.adapters.excel_exporter import OpenpyxlReadingSheetWriter
from document_reviewer.review_findings.adapters.sqlite_store import SQLiteFindingStore
from document_reviewer.review_findings.api import PersistenceError
from document_reviewer.review_findings.application import ReviewFindings
from document_reviewer.review_findings.domain import (
    DocumentAnchor,
    FindingPriority,
    PageProvenance,
)
from document_reviewer.review_findings.ui import FindingEditorDialog, ReviewFindingsPanel
from document_reviewer.review_workspace.api import DocumentLocation, DocumentRevisionId, Pagination
from document_reviewer.review_workspace.document_ui import _revision_id
from document_reviewer.shell import Workspace

REVISION = DocumentRevisionId(UUID("10000000-0000-4000-8000-000000000001"))
CAMPAIGN = CampaignId(UUID("20000000-0000-4000-8000-000000000001"))
DAL = DalId(UUID("30000000-0000-4000-8000-000000000001"))


@pytest.fixture
def findings_workspace(qtbot, tmp_path: Path):
    owner = QObject()
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    service = ReviewFindings(store, store, lambda: datetime(2026, 12, 2, tzinfo=UTC))
    workspace = Workspace(owner, tmp_path / "campaigns.sqlite3", service)
    qtbot.addWidget(workspace)
    yield workspace
    workspace.destroy()
    from shiboken6 import delete

    delete(workspace)
    delete(owner)


def test_text_selection_captures_excerpt_and_repositions(findings_workspace) -> None:
    workspace = findings_workspace
    reader = workspace.reader
    reader.show_text("Architecture review text", REVISION)
    cursor = reader.text.textCursor()
    cursor.setPosition(13)
    cursor.setPosition(19, QTextCursor.MoveMode.KeepAnchor)
    reader.text.setTextCursor(cursor)

    selected = reader.selected_text_and_location()
    assert selected == ("review", None, 13, None)
    assert reader.navigate_to(None, 13)
    assert reader.text.textCursor().position() == 13


def test_campaign_shell_attaches_findings_panel_to_public_ids(findings_workspace) -> None:
    workspace = findings_workspace
    workspace.attach_review_findings(CAMPAIGN, DAL)
    assert workspace.findings_panel is not None
    assert workspace.findings_panel.campaign_id == CAMPAIGN
    assert workspace.findings_panel.dal_id == DAL
    assert workspace.findings_action.text() == "Remarques (0)"


def test_failed_dashboard_count_is_unavailable(findings_workspace, monkeypatch) -> None:
    workspace = findings_workspace

    def fail(_campaign_id, _dal_id):
        raise PersistenceError("Synthetic storage failure")

    monkeypatch.setattr(workspace.review_findings, "list_for_dal", fail)
    assert workspace._count_findings(CAMPAIGN, DAL) is None


def test_document_revision_fingerprint_changes_with_source_bytes(tmp_path: Path) -> None:
    source = tmp_path / "synthetic.docx"
    source.write_bytes(b"first synthetic document")
    first = _revision_id(source)
    source.write_bytes(b"revised synthetic document")
    assert _revision_id(source) != first


def test_finding_editor_keeps_manual_page_provenance(qtbot) -> None:
    dialog = FindingEditorDialog(
        None,
        revision_id=REVISION,
        anchor=DocumentAnchor(
            revision_id=REVISION,
            location=DocumentLocation(REVISION, Pagination.WORD_EXPORT, 4, 3, 5),
            excerpt="Passage sélectionné",
        ),
    )
    qtbot.addWidget(dialog)
    dialog.reviewer.setText("Relectrice synthétique")
    dialog.comment.setPlainText("Clarifier la contrainte.")
    dialog.priority.setCurrentIndex(dialog.priority.findData(FindingPriority.P3))
    dialog.page.setText("5")

    text, priority, jira, anchor, reviewer = dialog.values()
    assert text == "Clarifier la contrainte."
    assert priority == FindingPriority.P3
    assert jira is None
    assert reviewer == "Relectrice synthétique"
    assert anchor is not None
    assert anchor.page_number == 5
    assert anchor.provenance == PageProvenance.MANUAL
    assert anchor.location is not None and anchor.location.page == 4


def test_panel_search_priority_filter_and_profile_are_local(qtbot, tmp_path: Path) -> None:
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    store.set_name("Profil initial")
    service = ReviewFindings(store, store, lambda: datetime(2026, 12, 2, tzinfo=UTC))
    service.create(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=REVISION,
        text="Clarifier le flux de données",
        priority=FindingPriority.P1,
        anchor=DocumentAnchor(
            revision_id=REVISION,
            location=DocumentLocation(REVISION, Pagination.SOURCE_PDF, 2, 0, 8),
            excerpt="Flux de données",
        ),
    )
    service.create(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=REVISION,
        text="Préciser le propriétaire",
        priority=FindingPriority.P2,
    )
    panel = ReviewFindingsPanel(
        service,
        OpenpyxlReadingSheetWriter(),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision=lambda: REVISION,
        selected_anchor=lambda: None,
        navigate=lambda _anchor: True,
        source_path=lambda: tmp_path / "synthetic-BO-V2.docx",
    )
    qtbot.addWidget(panel)
    assert panel.heading.text() == "Remarques (2)"
    assert panel.table.rowCount() == 2
    panel.search.setText("propriétaire")
    assert panel.table.rowCount() == 1
    panel.search.clear()
    panel.priority_filter.setCurrentIndex(panel.priority_filter.findData(FindingPriority.P1))
    assert panel.table.rowCount() == 1
    service.set_reviewer_profile("Profil modifié")
    assert service.get_reviewer_profile() == "Profil modifié"
    assert store.list_for_dal(CAMPAIGN, DAL)[0].reviewer.name == "Profil initial"


def test_stale_anchor_requires_explicit_reassociation(qtbot, tmp_path: Path, monkeypatch) -> None:
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    store.set_name("Profil initial")
    service = ReviewFindings(store, store, lambda: datetime(2026, 12, 2, tzinfo=UTC))
    old_revision = REVISION
    new_revision = DocumentRevisionId(UUID("10000000-0000-4000-8000-000000000002"))
    service.create(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=old_revision,
        text="Réviser le mécanisme de reprise",
        anchor=DocumentAnchor(
            revision_id=old_revision,
            location=DocumentLocation(old_revision, Pagination.WORD_EXPORT, 2, 5, 6),
            excerpt="ancien passage",
        ),
    )
    new_anchor = DocumentAnchor(
        revision_id=new_revision,
        location=DocumentLocation(new_revision, Pagination.WORD_EXPORT, 3, 10, 6),
        excerpt="nouveau passage",
    )
    panel = ReviewFindingsPanel(
        service,
        OpenpyxlReadingSheetWriter(),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision=lambda: new_revision,
        selected_anchor=lambda: new_anchor,
        navigate=lambda _anchor: True,
        source_path=lambda: tmp_path / "synthetic.docx",
    )
    qtbot.addWidget(panel)
    panel.table.selectRow(0)
    panel.refresh_action_state()
    assert "à vérifier" in panel.table.item(0, 0).text()
    assert not panel.navigate_button.isEnabled()
    assert panel.reassociate_button.isEnabled()
    panel.export_fdl()
    assert "ancienne révision" in panel.status.text()
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )

    panel.reassociate_selected()

    updated = store.list_for_dal(CAMPAIGN, DAL)[0]
    assert updated.revision_id == new_revision
    assert updated.anchor == new_anchor


def test_add_edit_and_confirmed_delete_actions(qtbot, tmp_path: Path, monkeypatch) -> None:
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    store.set_name("Profil initial")
    service = ReviewFindings(store, store, lambda: datetime(2026, 12, 2, tzinfo=UTC))
    panel = ReviewFindingsPanel(
        service,
        OpenpyxlReadingSheetWriter(),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision=lambda: REVISION,
        selected_anchor=lambda: None,
        navigate=lambda _anchor: True,
        source_path=lambda: tmp_path / "synthetic.docx",
    )
    qtbot.addWidget(panel)
    monkeypatch.setattr(FindingEditorDialog, "exec", lambda _self: QDialog.DialogCode.Accepted)
    values = iter(
        [
            ("Nouvelle remarque", FindingPriority.P1, "ARC-12", None, "Profil initial"),
            ("Remarque modifiée", FindingPriority.P2, None, None, "Relectrice historique"),
        ]
    )
    monkeypatch.setattr(FindingEditorDialog, "values", lambda _self: next(values))

    counts: list[int] = []
    panel.count_changed.connect(counts.append)
    panel.add_finding()
    created = store.list_for_dal(CAMPAIGN, DAL)[0]
    assert created.text == "Nouvelle remarque"
    assert created.priority == FindingPriority.P1
    assert created.jira_reference == "ARC-12"
    panel.table.selectRow(0)
    panel.edit_finding()
    updated = store.get(created.id)
    assert updated is not None
    assert updated.text == "Remarque modifiée"
    assert updated.reviewer.name == "Relectrice historique"
    panel.table.selectRow(0)
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )
    panel.delete_finding()
    assert store.list_for_dal(CAMPAIGN, DAL) == []
    assert counts == [1, 1, 0]


def test_profile_and_single_dal_export_actions(qtbot, tmp_path: Path, monkeypatch) -> None:
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    store.set_name("Profil initial")
    service = ReviewFindings(store, store, lambda: datetime(2026, 12, 2, tzinfo=UTC))
    service.create(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=REVISION,
        text="Remarque confidentielle synthétique",
        reviewer_name="Profil initial",
    )
    destination = tmp_path / "synthetic-FDL.xlsx"
    panel = ReviewFindingsPanel(
        service,
        OpenpyxlReadingSheetWriter(),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision=lambda: REVISION,
        selected_anchor=lambda: None,
        navigate=lambda _anchor: True,
        source_path=lambda: tmp_path / "synthetic-BO-V2.docx",
    )
    qtbot.addWidget(panel)
    monkeypatch.setattr(
        QInputDialog,
        "getText",
        lambda *_args, **_kwargs: ("Profil modifié", True),
    )
    panel.edit_profile()
    assert service.get_reviewer_profile() == "Profil modifié"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *_args, **_kwargs: (str(destination), "Classeur Excel (*.xlsx)"),
    )
    panel.export_fdl()
    assert destination.exists()
    assert "générée" in panel.status.text()


def test_invalid_finding_stays_in_editor(qtbot) -> None:
    dialog = FindingEditorDialog(None, revision_id=REVISION, anchor=None)
    qtbot.addWidget(dialog)
    dialog.reviewer.setText("Relecteur synthétique")
    dialog.comment.setPlainText("Remarque à conserver")
    dialog.page.setText("0")
    dialog.accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.comment.toPlainText() == "Remarque à conserver"
    assert dialog.validation_error.text()
    dialog.page.setText("2")
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_local_save_failure_keeps_finding_editor_and_draft(findings_workspace, monkeypatch) -> None:
    workspace = findings_workspace
    workspace.attach_review_findings(CAMPAIGN, DAL)
    panel = workspace.findings_panel
    panel.revision = lambda: REVISION
    service = workspace.review_findings
    create = service.create
    attempts = 0

    def fail_once(**kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise PersistenceError("Synthetic storage failure")
        return create(**kwargs)

    def edit(dialog):
        if attempts == 0:
            dialog.reviewer.setText("Relecteur synthétique")
            dialog.comment.setPlainText("Remarque à conserver")
        else:
            assert dialog.validation_error.text() == "Enregistrement impossible. Réessayez."
            assert dialog.comment.toPlainText() == "Remarque à conserver"
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(service, "create", fail_once)
    monkeypatch.setattr(FindingEditorDialog, "exec", edit)
    panel.add_finding()

    assert attempts == 2
    assert [finding.text for finding in service.list_for_dal(CAMPAIGN, DAL)] == [
        "Remarque à conserver"
    ]


def test_reading_position_restores_only_matching_revision(findings_workspace) -> None:
    workspace = findings_workspace
    item_id = UUID(int=1)
    from document_reviewer.review_workspace.api import DocumentSelection

    workspace.current_id = item_id
    workspace.current_selection = DocumentSelection(item_id, REVISION, "DAL synthétique", "1")
    workspace.stack.setCurrentIndex(1)
    workspace.show()
    workspace.reader.show_text("\n".join(f"Ligne {i}" for i in range(200)), REVISION)
    scroll = workspace.reader.text.verticalScrollBar()
    scroll.setValue(30)
    assert scroll.value() == 30
    workspace._save_reading_position()
    scroll.setValue(0)
    workspace._restore_reading_position()
    assert scroll.value() == 30
    workspace.reader.restore_reading_position("text", 9_999_999_999)
    assert scroll.value() == scroll.maximum()
    different = DocumentRevisionId(UUID(int=2))
    workspace.reader.show_text("Nouvelle révision", different)
    assert workspace._reading_key() is None
