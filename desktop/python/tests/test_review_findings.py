from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from openpyxl import load_workbook

from document_reviewer.review_campaign.api import CampaignId, DalId
from document_reviewer.review_findings.adapters.excel_exporter import (
    HEADERS,
    OpenpyxlReadingSheetWriter,
)
from document_reviewer.review_findings.adapters.sqlite_store import SQLiteFindingStore
from document_reviewer.review_findings.application import (
    DestinationExistsError,
    FindingNotFoundError,
    ReviewFindings,
    build_reading_sheet,
)
from document_reviewer.review_findings.domain import (
    AnchorState,
    DocumentAnchor,
    FindingId,
    FindingPriority,
    PageProvenance,
    Reviewer,
    ReviewFinding,
)
from document_reviewer.review_workspace.adapters import SQLiteReferenceCatalog
from document_reviewer.review_workspace.api import DocumentLocation, DocumentRevisionId, Pagination

NOW = datetime(2026, 12, 2, 12, 30, tzinfo=UTC)
REVISION = DocumentRevisionId(UUID("10000000-0000-4000-8000-000000000001"))
CAMPAIGN = CampaignId(UUID("20000000-0000-4000-8000-000000000001"))
DAL = DalId(UUID("30000000-0000-4000-8000-000000000001"))


def make_finding(
    *,
    page: int | None = 1,
    start: int | None = 0,
    priority: FindingPriority | None = FindingPriority.P2,
    text: str = "Clarifier la frontière du composant",
    identifier: str | None = None,
    campaign_id: CampaignId = CAMPAIGN,
    dal_id: DalId = DAL,
) -> ReviewFinding:
    anchor = None
    if page is not None:
        location = (
            DocumentLocation(REVISION, Pagination.WORD_EXPORT, page, start, 1)
            if start is not None
            else None
        )
        anchor = DocumentAnchor(
            revision_id=REVISION,
            location=location,
            page=page if location is None else None,
            page_provenance=PageProvenance.MANUAL if location is None else None,
            paragraph="3.2",
            excerpt="Le composant traite les demandes.",
            logical_position=start,
        )
    return ReviewFinding(
        id=FindingId(UUID(identifier) if identifier else uuid4()),
        campaign_id=campaign_id,
        dal_id=dal_id,
        revision_id=REVISION,
        reviewer=Reviewer("Alex Martin"),
        created_at=NOW,
        modified_at=NOW,
        priority=priority,
        jira_reference="ARCH-42",
        anchor=anchor,
        text=text,
    )


def make_service(tmp_path: Path) -> tuple[ReviewFindings, SQLiteFindingStore]:
    store = SQLiteFindingStore(tmp_path / "review.sqlite3")
    store.set_name("Camille Relectrice")
    service = ReviewFindings(store, store, lambda: NOW)
    return service, store


def test_finding_create_update_delete_and_profile_history(tmp_path: Path) -> None:
    service, store = make_service(tmp_path)
    created = service.create(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=REVISION,
        text="  Examiner la journalisation.  ",
        priority=FindingPriority.P0,
        reviewer_name="Camille Relectrice",
    )
    assert created.text == "Examiner la journalisation."
    assert created.id != FindingId(UUID(str(DAL)))
    store.set_name("Nouvelle identité")
    assert store.get(created.id) == created

    updated = service.update(
        CAMPAIGN,
        DAL,
        created.id,
        text="Conserver le détail du contexte.",
        priority=None,
        jira_reference=None,
        anchor=None,
        reviewer_name="Camille Relectrice",
        revision_id=REVISION,
    )
    assert updated.created_at == created.created_at
    assert updated.modified_at == NOW
    assert updated.reviewer.name == "Camille Relectrice"
    assert service.list_for_dal(CAMPAIGN, DAL) == [updated]
    service.delete(CAMPAIGN, DAL, created.id)
    assert service.list_for_dal(CAMPAIGN, DAL) == []


def test_sqlite_restores_anchors_and_keeps_campaigns_independent(tmp_path: Path) -> None:
    store = SQLiteFindingStore(tmp_path / "review.sqlite3")
    first = make_finding()
    another_campaign = CampaignId(UUID("20000000-0000-4000-8000-000000000002"))
    another_dal = DalId(UUID("30000000-0000-4000-8000-000000000002"))
    second = make_finding(campaign_id=another_campaign, dal_id=another_dal)
    store.save(first)
    store.save(second)

    reopened = SQLiteFindingStore(tmp_path / "review.sqlite3")
    assert reopened.get(first.id) == first
    assert reopened.list_for_dal(CAMPAIGN, DAL) == [first]
    assert reopened.list_for_dal(another_campaign, another_dal) == [second]


def test_update_and_delete_are_scoped_to_campaign_and_dal(tmp_path: Path) -> None:
    service, store = make_service(tmp_path)
    finding = service.create(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=REVISION,
        text="Remarque confidentielle synthétique",
    )
    other_campaign = CampaignId(UUID("20000000-0000-4000-8000-000000000002"))
    other_dal = DalId(UUID("30000000-0000-4000-8000-000000000002"))
    with pytest.raises(FindingNotFoundError):
        service.update(
            other_campaign,
            other_dal,
            finding.id,
            text="Modification non autorisée",
            priority=None,
            jira_reference=None,
            anchor=None,
            reviewer_name="Autre relecteur",
            revision_id=REVISION,
        )
    with pytest.raises(FindingNotFoundError):
        service.delete(other_campaign, other_dal, finding.id)
    assert store.get(finding.id) == finding


def test_priorities_and_anchor_revision_invariants() -> None:
    with pytest.raises(ValueError):
        FindingPriority("P10")
    with pytest.raises(ValueError):
        DocumentAnchor(REVISION, page=0, page_provenance=PageProvenance.MANUAL)
    estimated = DocumentAnchor(REVISION, page=2, page_provenance=PageProvenance.ESTIMATED)
    assert estimated.provenance == PageProvenance.ESTIMATED
    with pytest.raises(ValueError):
        DocumentAnchor(REVISION, page=2, page_provenance=PageProvenance.WORD)
    stale = make_finding().anchor
    assert stale is not None
    current_revision = DocumentRevisionId(UUID("10000000-0000-4000-8000-000000000002"))
    assert stale.state_for(current_revision) == AnchorState.CHECK_REQUIRED
    assert stale.state_for(REVISION) == AnchorState.CURRENT


@pytest.mark.parametrize(
    ("filename", "expected_bo_fo", "expected_version"),
    [
        ("DAL_BO_FO_V12.docx", "BO", "12"),
        ("DAL_FO_V3 final.docx", "FO", "3"),
        ("DAL_BO_V123.docx", "BO", ""),
        ("DAL-FO-V12X.docx", "FO", "12"),
        ("DAL-FO-V7.docx", "FO", "7"),
        ("DAL-AV4.docx", "NA", ""),
        ("DAL-V4.docx", "NA", "4"),
        ("DAL-no-version.docx", "NA", ""),
    ],
)
def test_filename_metadata_matches_vba_rules(
    filename: str, expected_bo_fo: str, expected_version: str
) -> None:
    sheet = build_reading_sheet([], source_filename=filename)
    assert sheet.metadata.bo_fo == expected_bo_fo
    assert sheet.metadata.dal_version == expected_version


def test_sheet_order_and_sequential_export_references() -> None:
    late = make_finding(page=2, start=0)
    earlier_position = make_finding(page=1, start=4)
    first_position = make_finding(page=1, start=1)
    no_anchor = make_finding(page=None)
    sheet = build_reading_sheet(
        [late, earlier_position, no_anchor, first_position],
        source_filename="DAL_FO_V5.docx",
    )
    assert [row.finding.id for row in sheet.rows] == [
        first_position.id,
        earlier_position.id,
        late.id,
        no_anchor.id,
    ]
    assert [row.reference for row in sheet.rows] == [1, 2, 3, 4]
    assert sheet.rows[-1].page_and_paragraph == ""
    assert sheet.rows[0].page_and_paragraph == "1, paragraphe 3.2"


def test_non_exact_localizations_are_explicit_in_export() -> None:
    manually_paged = make_finding(page=6, start=None)
    estimated_anchor = DocumentAnchor(
        revision_id=REVISION,
        page=7,
        page_provenance=PageProvenance.ESTIMATED,
        paragraph="4.1",
    )
    estimated = ReviewFinding(
        id=FindingId(uuid4()),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=REVISION,
        reviewer=Reviewer("Alex Martin"),
        created_at=NOW,
        modified_at=NOW,
        priority=None,
        jira_reference=None,
        anchor=estimated_anchor,
        text="Remarque estimée",
    )
    logical_anchor = DocumentAnchor(
        revision_id=REVISION,
        logical_position=42,
        excerpt="Extrait sans page",
    )
    logical = ReviewFinding(
        id=FindingId(uuid4()),
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        revision_id=REVISION,
        reviewer=Reviewer("Alex Martin"),
        created_at=NOW,
        modified_at=NOW,
        priority=None,
        jira_reference=None,
        anchor=logical_anchor,
        text="Remarque sans pagination",
    )
    sheet = build_reading_sheet([manually_paged, estimated, logical], source_filename="DAL_V2.docx")
    locations = {row.finding.id: row.page_and_paragraph for row in sheet.rows}
    assert locations[manually_paged.id] == "Page saisie : 6, paragraphe 3.2"
    assert locations[estimated.id] == "Page estimée : 7, paragraphe 4.1"
    assert locations[logical.id] == "position texte 42"


def test_excel_workbook_uses_legacy_detail_schema_and_text_cells(tmp_path: Path) -> None:
    finding = make_finding(
        text='=HYPERLINK("https://example.invalid","ouvrir")\nDeuxième ligne éàç',
    )
    sheet = build_reading_sheet([finding], source_filename="DAL_BO_V2.docx")
    destination = tmp_path / "fiche.xlsx"
    OpenpyxlReadingSheetWriter().write(sheet, destination)

    workbook = load_workbook(destination, data_only=False)
    assert workbook.sheetnames == ["Detail"]
    worksheet = workbook["Detail"]
    assert tuple(cell.value for cell in worksheet[1]) == HEADERS
    assert HEADERS == (
        "RefFDL",
        "Relecteur",
        "Date ouverture remarque",
        "Priorite",
        "JIRA",
        "BO / FO",
        "Version",
        "Page, Paragraphe",
        "Contenu - Si applicable",
        "Remarque",
    )
    assert worksheet["A2"].value == 1
    assert worksheet["C2"].value == "2026-12-02"
    assert worksheet["D2"].value == "P2"
    assert worksheet["F2"].value == "BO"
    assert worksheet["G2"].value == "2"
    assert worksheet["I2"].value == "Le composant traite les demandes."
    assert worksheet["J2"].value == finding.text
    assert worksheet["J2"].data_type == "s"
    assert all(cell.data_type != "f" for row in worksheet.iter_rows(min_row=2) for cell in row)
    assert worksheet["J1"].font.bold
    assert worksheet.column_dimensions["J"].width >= 60
    assert worksheet["J2"].alignment.wrap_text
    workbook.close()


def test_export_confirm_overwrite_and_reopen_validation(tmp_path: Path) -> None:
    service, store = make_service(tmp_path)
    service.create(campaign_id=CAMPAIGN, dal_id=DAL, revision_id=REVISION, text="Remarque")
    destination = tmp_path / "DAL.xlsx"
    writer = OpenpyxlReadingSheetWriter()
    service.export_dal(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        source_filename="DAL_V2.docx",
        destination=destination,
        writer=writer,
    )
    with pytest.raises(DestinationExistsError):
        service.export_dal(
            campaign_id=CAMPAIGN,
            dal_id=DAL,
            source_filename="DAL_V2.docx",
            destination=destination,
            writer=writer,
        )
    assert len(service.list_for_dal(CAMPAIGN, DAL)) == 1
    assert load_workbook(destination, read_only=True).sheetnames == ["Detail"]


def test_fdl_export_omits_local_source_references(tmp_path: Path) -> None:
    service, _ = make_service(tmp_path)
    references = SQLiteReferenceCatalog(tmp_path / "review.sqlite3")
    query = "https://example.invalid/page?key=synthetic-local-value#section"
    references.save_reference("confluence", DAL, query, "Confluence", confirmed=True)
    service.create(campaign_id=CAMPAIGN, dal_id=DAL, revision_id=REVISION, text="Remarque")
    path = tmp_path / "DAL.xlsx"
    service.export_dal(
        campaign_id=CAMPAIGN,
        dal_id=DAL,
        source_filename="DAL_V2.docx",
        destination=path,
        writer=OpenpyxlReadingSheetWriter(),
    )
    workbook = load_workbook(path)
    try:
        for row in workbook["Detail"].iter_rows():
            for cell in row:
                assert "synthetic-local-value" not in str(cell.value)
                assert cell.hyperlink is None
    finally:
        workbook.close()


def test_campaign_export_creates_individual_sheets_and_is_deterministic(tmp_path: Path) -> None:
    service, _ = make_service(tmp_path)
    second_dal = DalId(UUID("30000000-0000-4000-8000-000000000002"))
    service.create(campaign_id=CAMPAIGN, dal_id=DAL, revision_id=REVISION, text="DAL un")
    service.create(campaign_id=CAMPAIGN, dal_id=second_dal, revision_id=REVISION, text="DAL deux")
    exports = service.export_campaign(
        campaign_id=CAMPAIGN,
        dal_sources=[(DAL, "DAL_BO_V2.docx"), (second_dal, "DAL_BO_V2.docx")],
        destination_directory=tmp_path / "batch",
        writer=OpenpyxlReadingSheetWriter(),
    )
    assert len(exports) == 2
    assert exports[0].path != exports[1].path
    assert all(Path(export.path).exists() for export in exports)
    assert all(
        load_workbook(export.path, read_only=True).sheetnames == ["Detail"] for export in exports
    )
