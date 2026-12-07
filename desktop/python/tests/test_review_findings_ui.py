from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QLineEdit, QMessageBox

from document_reviewer.design_system import install
from document_reviewer.review_campaign.api import CampaignId, DalId
from document_reviewer.review_findings.adapters.excel_exporter import OpenpyxlReadingSheetWriter
from document_reviewer.review_findings.adapters.sqlite_store import SQLiteFindingStore
from document_reviewer.review_findings.adapters.word_comments import read_word_comments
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
from tests.test_word_comments import write_copy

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


@pytest.fixture
def passive_reader(qapp):
    from shiboken6 import delete

    from document_reviewer.review_workspace.docx_ui import DocxPreview
    from document_reviewer.review_workspace.pdf_ui import QtDocumentReader

    owner = QObject()
    reader = QtDocumentReader(DocxPreview(owner))
    yield reader
    delete(reader)
    delete(owner)


def test_text_selection_captures_excerpt_and_repositions(passive_reader) -> None:
    reader = passive_reader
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
    assert panel.heading.text() == "2 au total"
    assert panel.list.count() == 2
    panel.search.setText("propriétaire")
    assert panel.list.count() == 1
    assert panel.heading.text() == "1 / 2"
    panel.search.setText("sans résultat")
    assert panel.list.count() == 0
    assert "ne correspond" in panel.empty.text()
    panel.search.clear()
    panel.priority_filter.setCurrentIndex(panel.priority_filter.findData(FindingPriority.P1))
    assert panel.list.count() == 1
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
    panel.list.setCurrentRow(0)
    panel.refresh_action_state()
    assert "à vérifier" in panel.list.item(0).data(Qt.ItemDataRole.AccessibleTextRole)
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
    panel.list.setCurrentRow(0)
    panel.edit_finding()
    updated = store.get(created.id)
    assert updated is not None
    assert updated.text == "Remarque modifiée"
    assert updated.reviewer.name == "Relectrice historique"
    panel.list.setCurrentRow(0)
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

    def set_export_options(dialog):
        inputs = dialog.findChildren(QLineEdit)
        assert inputs[0].placeholderText() == "BO"
        assert inputs[1].placeholderText() == "2"
        inputs[0].setText("FO")
        inputs[1].setText("V7")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", set_export_options)
    panel.export_options.trigger()
    assert panel.bo_fo_override == "FO"
    assert panel.version_override == "V7"
    panel.resize(245, 580)
    panel.show()
    assert panel.export_button.isVisible()
    assert panel.export_button.text() == "Exporter la fiche Excel…"
    assert panel.export_button.geometry().right() < panel.width()
    assert panel.export_button.width() >= panel.export_button.sizeHint().width()
    qtbot.mouseClick(panel.export_button, Qt.MouseButton.LeftButton)
    assert panel.operations.cover.isVisible()
    qtbot.waitUntil(lambda: panel.operations.job is None)
    assert not panel.operations.cover.isVisible()
    assert destination.exists()
    from openpyxl import load_workbook

    workbook = load_workbook(destination)
    try:
        assert workbook["Detail"]["F2"].value == "FO"
        assert workbook["Detail"]["G2"].value == "V7"
    finally:
        workbook.close()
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


def test_passive_reader_bounds_restored_position(passive_reader) -> None:
    reader = passive_reader
    reader.resize(250, 200)
    reader.show()
    reader.show_text("\n".join(f"Ligne {i}" for i in range(200)), REVISION)
    reader.tabs.setCurrentWidget(reader.text)
    scroll = reader.text.verticalScrollBar()
    reader.restore_reading_position("text", 30)
    assert scroll.value() == 30
    reader.restore_reading_position("text", 9_999_999_999)
    assert scroll.value() == scroll.maximum()


def test_narrow_remark_keeps_full_text_and_refreshes_word_comment(
    qtbot, qapp, tmp_path: Path, monkeypatch
) -> None:
    install(qapp)
    source = tmp_path / "synthetic-BO-V2.docx"
    first = (
        "Vérifier la répartition des responsabilités entre les composants, "
        "et préciser ce qui se passe en cas de reprise différée. "
        "Un exemple synthétique donnerait un repère."
    )
    write_copy(source, f"#1 {first}")
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    service = ReviewFindings(
        store,
        store,
        lambda: datetime(2026, 12, 2, tzinfo=UTC),
        lambda campaign, dal: read_word_comments(source, campaign, dal, REVISION),
    )
    panel = ReviewFindingsPanel(
        service,
        OpenpyxlReadingSheetWriter(),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision=lambda: REVISION,
        selected_anchor=lambda: None,
        navigate=None,
        source_path=lambda: source,
    )
    qtbot.addWidget(panel)
    panel.resize(420, 580)
    panel.show()
    qtbot.waitUntil(lambda: panel.list.viewport().width() > 350)
    item = panel.list.item(0)
    assert item is not None
    assert item.text() == first
    assert "Priorité P1 · Word" in item.data(Qt.ItemDataRole.AccessibleTextRole)
    wide_height = panel.list.visualItemRect(item).height()
    service.create(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=REVISION,
        text="Une remarque locale après le commentaire Word",
        reviewer_name="Relecteur fictif",
    )
    panel.refresh()
    item = next(
        panel.list.item(i) for i in range(panel.list.count()) if panel.list.item(i).text() == first
    )
    position = panel.list.row(item)
    assert position == 0
    panel.resize(245, 580)
    qtbot.waitUntil(lambda: panel.list.visualItemRect(item).height() > wide_height)
    qtbot.waitUntil(
        lambda: panel.list.visualItemRect(panel.list.item(1)).top()
        > panel.list.visualItemRect(item).bottom()
    )
    assert panel.list.horizontalScrollBar().maximum() == 0
    assert not panel.selection_toolbar.isVisible()

    panel.list.setCurrentRow(0)
    assert panel.selection_toolbar.isVisible()
    assert panel.details_button.isEnabled()
    assert not panel.edit_button.isVisible()
    assert not panel.delete_button.isEnabled()

    def inspect(dialog):
        assert dialog.windowTitle() == "Détail de la remarque"
        from PySide6.QtWidgets import QTextEdit

        assert dialog.findChild(QTextEdit).toPlainText() == first
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", inspect)
    qtbot.keyClick(panel.list, Qt.Key.Key_Return)

    write_copy(source, "#2 Commentaire corrigé dans Word")
    panel.refresh_button.trigger()
    updated = panel.list.currentItem()
    assert updated is not None and updated.isSelected()
    assert updated.text() == "Commentaire corrigé dans Word"
    assert "Commentaires Word actualisés (1)" in panel.status.text()
    assert not panel.edit_button.isEnabled()


def test_clicking_a_saved_word_remark_goes_to_its_passage(qtbot, tmp_path):
    source = tmp_path / "synthetic.docx"
    write_copy(source, "#2 Vérifier ce passage")
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    service = ReviewFindings(
        store,
        store,
        lambda: datetime(2026, 12, 2, tzinfo=UTC),
        lambda campaign, dal: read_word_comments(source, campaign, dal, REVISION),
    )
    current_revision = REVISION
    clicked = []

    def navigate(finding, completed):
        clicked.append(finding)
        completed("")

    panel = ReviewFindingsPanel(
        service,
        OpenpyxlReadingSheetWriter(),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision=lambda: current_revision,
        selected_anchor=lambda: None,
        navigate=None,
        navigate_word=navigate,
        source_path=lambda: source,
    )
    qtbot.addWidget(panel)
    panel.resize(420, 580)
    panel.show()
    item = panel.list.item(0)
    position = panel.list.visualItemRect(item).center()
    assert not panel.navigate_button.isEnabled()
    qtbot.mouseClick(panel.list.viewport(), Qt.MouseButton.LeftButton, pos=position)
    assert len(clicked) == 1
    assert clicked[0].text == "Vérifier ce passage"
    assert clicked[0].word_body == "#2 Vérifier ce passage"
    assert clicked[0].anchor.excerpt == "Passage"
    assert panel.navigate_button.isEnabled()

    current_revision = DocumentRevisionId(UUID("10000000-0000-4000-8000-000000000002"))
    panel.refresh_action_state()
    qtbot.mouseClick(panel.list.viewport(), Qt.MouseButton.LeftButton, pos=position)
    assert len(clicked) == 1
    assert not panel.navigate_button.isEnabled()


def test_word_refresh_reads_date_optional_comments_and_diagnoses_read_errors(qtbot, tmp_path):
    source = tmp_path / "private-name-sentinel.docx"
    write_copy(source, None)
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    current_revision = REVISION
    refresh_revision_ok = True
    newer_revision = DocumentRevisionId(UUID("10000000-0000-4000-8000-000000000002"))
    reads = []

    def read_comments(campaign, dal):
        reads.append(current_revision)
        return read_word_comments(source, campaign, dal, current_revision)

    def refresh_document_revision():
        nonlocal current_revision
        if not refresh_revision_ok:
            return False
        current_revision = newer_revision
        return True

    service = ReviewFindings(
        store,
        store,
        lambda: datetime(2026, 12, 2, tzinfo=UTC),
        read_comments,
    )
    panel = ReviewFindingsPanel(
        service,
        OpenpyxlReadingSheetWriter(),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision=lambda: current_revision,
        selected_anchor=lambda: None,
        navigate=None,
        source_path=lambda: source,
        refresh_document_revision=refresh_document_revision,
    )
    qtbot.addWidget(panel)
    assert reads == [REVISION]
    assert panel.list.count() == 0

    write_copy(source, "Nouveau commentaire après enregistrement", date="")
    panel.refresh_button.trigger()
    assert reads == [REVISION, newer_revision]
    assert panel.findings[0].revision_id == newer_revision
    assert panel.list.count() == 1
    assert panel.list.item(0).text() == "Nouveau commentaire après enregistrement"
    assert panel.export_button.isEnabled()

    refresh_revision_ok = False
    panel.refresh_button.trigger()
    assert reads == [REVISION, newer_revision]
    assert "DOCX-REVISION" in panel.status.text()
    assert not panel.export_button.isEnabled()

    refresh_revision_ok = True
    source.write_bytes(b"partial upload")
    panel.refresh_button.trigger()
    assert panel.list.count() == 1  # Keep the last complete view without allowing export.
    assert panel.heading.text() == "Lecture incomplète"
    assert "DOCX-PACKAGE" in panel.status.text()
    assert "private-name-sentinel" not in panel.status.text()
    assert not panel.export_button.isEnabled()

    write_copy(source, "Nouveau commentaire après enregistrement", date="")
    panel.refresh_button.trigger()
    assert panel.list.count() == 1
    assert panel.heading.text() == "1 au total"
    assert panel.export_button.isEnabled()


def test_partial_word_read_navigates_and_requires_marked_export(qtbot, tmp_path, monkeypatch):
    from openpyxl import load_workbook

    from document_reviewer.review_findings.adapters.excel_exporter import HEADERS

    source = tmp_path / "synthetic.docx"
    write_copy(
        source,
        "Historique conservé",
        extra_comments=(
            "<w:comment w:id='8' w:author='Alice'><w:p/></w:comment>"
            "<w:comment w:id='9' w:author='Alice'><w:p><w:r>"
            "<w:t>Remarque sans passage</w:t></w:r></w:p></w:comment>"
        ),
    )
    store = SQLiteFindingStore(tmp_path / "findings.sqlite3")
    service = ReviewFindings(
        store,
        store,
        lambda: datetime(2026, 12, 2, tzinfo=UTC),
        lambda campaign, dal: read_word_comments(source, campaign, dal, REVISION),
    )
    clicked = []

    def navigate(finding, completed):
        clicked.append(finding)
        completed("")

    panel = ReviewFindingsPanel(
        service,
        OpenpyxlReadingSheetWriter(),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision=lambda: REVISION,
        selected_anchor=lambda: None,
        navigate=None,
        navigate_word=navigate,
        source_path=lambda: source,
    )
    qtbot.addWidget(panel)
    panel.resize(420, 580)
    panel.show()
    assert panel.list.count() == 2
    assert panel.list.item(0).text() == "Historique conservé"
    assert panel.heading.text() == "Lecture partielle · Non lus : 1"
    assert "Commentaires Word non lus : 1" in panel.status.text()
    assert panel.export_button.isEnabled()
    assert panel.export_button.text() == "Exporter la fiche partielle…"

    def click_item(row):
        position = panel.list.visualItemRect(panel.list.item(row)).center()
        qtbot.mouseClick(panel.list.viewport(), Qt.MouseButton.LeftButton, pos=position)

    click_item(0)
    assert len(clicked) == 1
    assert clicked[0].text == "Historique conservé"
    assert "Commentaires Word non lus : 1" in panel.status.text()
    click_item(1)
    assert len(clicked) == 1
    assert "Aucun passage précis" in panel.status.text()

    confirmed = False
    asked = []

    def confirm(_owner, title, message, *_buttons):
        assert title == "Exporter une fiche partielle ?"
        assert "Remarques lisibles : 2" in message
        assert "Commentaires Word non lus : 1" in message
        asked.append(message)
        return QMessageBox.StandardButton.Yes if confirmed else QMessageBox.StandardButton.Cancel

    output = tmp_path / "synthetic-FDL-PARTIEL.xlsx"
    destinations = []

    def destination(_owner, _title, proposed, _filter):
        assert Path(proposed).name.endswith("-FDL-PARTIEL.xlsx")
        destinations.append(proposed)
        return str(output), ""

    monkeypatch.setattr(QMessageBox, "question", confirm)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", destination)
    panel.export_button.click()
    assert len(asked) == 1
    assert not destinations
    assert not output.exists()
    confirmed = True
    panel.export_button.click()
    qtbot.waitUntil(lambda: panel.operations.job is None)
    assert len(destinations) == 1
    book = load_workbook(output)
    try:
        assert book.sheetnames == ["Detail", "Informations"]
        assert book.active.title == "Detail"
        assert tuple(cell.value for cell in book["Detail"][1]) == HEADERS
        assert book["Detail"]["A1"].comment is not None
        assert book["Detail"].max_row == 3
        assert book["Informations"]["B2"].value == 2
        assert book["Informations"]["B3"].value == 1
    finally:
        book.close()

    source.write_bytes(b"fichier illisible")
    panel.refresh_button.trigger()
    assert not panel.export_button.isEnabled()
    click_item(0)
    assert len(clicked) == 1
    panel.export_fdl()
    assert len(asked) == 2
    assert len(destinations) == 1

    write_copy(source, "Historique conservé")
    panel.refresh_button.trigger()
    assert panel.list.count() == 1
    assert panel.heading.text() == "1 au total"
    assert panel.export_button.isEnabled()
