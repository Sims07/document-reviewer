from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from document_reviewer.review_campaign.api import CampaignId, DalId
from document_reviewer.review_findings.adapters.excel_exporter import OpenpyxlReadingSheetWriter
from document_reviewer.review_findings.adapters.sqlite_store import SQLiteFindingStore
from document_reviewer.review_findings.adapters.word_comments import read_word_comments
from document_reviewer.review_findings.application import ReviewFindings
from document_reviewer.review_findings.domain import (
    FindingOrigin,
    FindingPriority,
    Reviewer,
    ReviewFinding,
)
from document_reviewer.review_findings.ports import (
    PartialWordComments,
    WordCommentsError,
    WordCommentsErrorCode,
)
from document_reviewer.review_workspace.api import DocumentRevisionId

NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


DATE_UTC_NS = "http://schemas.microsoft.com/office/word/2023/wordml/word16du"
LEGACY_TIME = "w:date='2026-12-04T08:00:00Z'"


def write_copy(
    path: Path, text: str | None, *, date: str = LEGACY_TIME, extra_comments: str = ""
) -> None:
    marker_start = "<w:commentRangeStart w:id='7'/>" if text is not None else ""
    marker_end = "<w:commentRangeEnd w:id='7'/>" if text is not None else ""
    body = f"<w:p>{marker_start}<w:r><w:t>Passage</w:t></w:r>{marker_end}</w:p>"
    document = f"<w:document xmlns:w='{NS}'><w:body>{body}</w:body></w:document>"
    with ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
        if text is not None:
            content = f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
            metadata = f"w:id='7' w:author='Alice' {date}"
            comment = f"<w:comment {metadata}>{content}</w:comment>"
            comments = (
                f"<w:comments xmlns:w='{NS}' xmlns:w16du='{DATE_UTC_NS}'>"
                f"{comment}{extra_comments}</w:comments>"
            )
            archive.writestr("word/comments.xml", comments)


def test_word_comments_projection_tracks_edits_and_deletions(tmp_path: Path) -> None:
    campaign, dal = CampaignId(uuid4()), DalId(uuid4())
    revision = DocumentRevisionId(uuid4())
    path = tmp_path / "copy.docx"
    write_copy(path, "#2 Vérifier le contrat")
    store = SQLiteFindingStore(tmp_path / "review.db")
    service = ReviewFindings(
        store,
        store,
        lambda: datetime.now(UTC),
        lambda c, d: read_word_comments(path, c, d, revision),
    )
    service.create(
        campaign_id=campaign,
        dal_id=dal,
        revision_id=revision,
        text="Remarque locale",
        reviewer_name="Bob",
    )
    findings = service.list_for_dal(campaign, dal)
    word = next(f for f in findings if f.origin is FindingOrigin.WORD)
    assert word.reviewer.name == "Alice"
    assert word.text == "Vérifier le contrat"
    assert word.priority is FindingPriority.P2
    assert word.anchor is not None
    assert word.anchor.excerpt == "Passage"
    assert word.anchor.page_number is None
    assert len(service.list_for_dal(campaign, dal)) == 2
    write_copy(path, "#1 Nouveau texte")
    updated = service.list_for_dal(campaign, dal)[1]
    assert updated.id == word.id
    assert updated.text == "Nouveau texte"
    target = tmp_path / "fdl.xlsx"
    service.export_dal(
        campaign_id=campaign,
        dal_id=dal,
        source_filename="DAL_BO_V3.docx",
        destination=target,
        writer=OpenpyxlReadingSheetWriter(),
    )
    workbook = load_workbook(target, read_only=True)
    try:
        assert workbook["Detail"].max_row == 3
        texts = {workbook["Detail"].cell(row=i, column=10).value for i in (2, 3)}
        assert texts == {"Remarque locale", "Nouveau texte"}
    finally:
        workbook.close()
    write_copy(path, None)
    assert len(service.list_for_dal(campaign, dal)) == 1
    assert len(store.list_for_dal(campaign, dal)) == 1


def test_corrupt_word_copy_does_not_export_empty_report(tmp_path: Path) -> None:
    path = tmp_path / "copy.docx"
    path.write_bytes(b"not a zip")
    campaign = CampaignId(uuid4())
    dal = DalId(uuid4())
    revision = DocumentRevisionId(uuid4())
    with pytest.raises(WordCommentsError) as failure:
        read_word_comments(path, campaign, dal, revision)
    assert failure.value.code is WordCommentsErrorCode.PACKAGE


def test_campaign_export_preflight_prevents_partial_report(tmp_path: Path) -> None:
    campaign = CampaignId(uuid4())
    first, second = DalId(uuid4()), DalId(uuid4())
    revision = DocumentRevisionId(uuid4())
    valid = tmp_path / "valid.docx"
    broken = tmp_path / "broken.docx"
    write_copy(valid, "Commentaire")
    broken.write_bytes(b"invalid")
    store = SQLiteFindingStore(tmp_path / "review.db")

    def read_comments(c: CampaignId, d: DalId) -> list[ReviewFinding]:
        path = valid if d == first else broken
        return read_word_comments(path, c, d, revision)

    service = ReviewFindings(store, store, lambda: datetime.now(UTC), read_comments)
    destination = tmp_path / "exports"
    with pytest.raises(WordCommentsError):
        service.export_campaign(
            campaign_id=campaign,
            dal_sources=[(first, "DAL1.docx"), (second, "DAL2.docx")],
            destination_directory=destination,
            writer=OpenpyxlReadingSheetWriter(),
        )
    assert not list(destination.glob("*.xlsx"))


@pytest.mark.parametrize(
    ("date", "expected"),
    [
        ("", None),
        ("w:date='date inconnue'", None),
        ("w:date='2026-12-04T08:00:00'", datetime(2026, 12, 4, 8)),
        ("w16du:dateUtc='2026-12-04T08:00:00Z'", datetime(2026, 12, 4, 8, tzinfo=UTC)),
    ],
)
def test_word_reads_a_saved_comment_without_a_legacy_timestamp(tmp_path, date, expected):
    path = tmp_path / "synthetic.docx"
    write_copy(path, "Nouvelle remarque enregistrée", date=date)
    findings = read_word_comments(
        path, CampaignId(uuid4()), DalId(uuid4()), DocumentRevisionId(uuid4())
    )
    assert len(findings) == 1
    assert findings[0].text == "Nouvelle remarque enregistrée"
    assert findings[0].created_at == expected
    assert findings[0].modified_at == expected


def test_missing_comment_timestamp_exports_a_blank_date_not_an_invented_date(tmp_path):
    campaign, dal = CampaignId(uuid4()), DalId(uuid4())
    revision = DocumentRevisionId(uuid4())
    path = tmp_path / "synthetic.docx"
    write_copy(path, "Commentaire sans date", date="")
    store = SQLiteFindingStore(tmp_path / "review.db")
    service = ReviewFindings(
        store,
        store,
        lambda: datetime.now(UTC),
        lambda c, d: read_word_comments(path, c, d, revision),
    )
    target = tmp_path / "reading-sheet.xlsx"
    service.export_dal(
        campaign_id=campaign,
        dal_id=dal,
        source_filename="DAL_V1.docx",
        destination=target,
        writer=OpenpyxlReadingSheetWriter(),
    )
    report = load_workbook(target, read_only=True)
    try:
        assert report["Detail"].cell(row=2, column=3).value is None
        assert report["Detail"].cell(row=2, column=10).value == "Commentaire sans date"
    finally:
        report.close()


def test_reader_reports_inaccessible_file_without_revealing_the_path(tmp_path):
    missing = tmp_path / "private-path-sentinel.docx"
    with pytest.raises(WordCommentsError) as failure:
        read_word_comments(
            missing, CampaignId(uuid4()), DalId(uuid4()), DocumentRevisionId(uuid4())
        )
    assert failure.value.code is WordCommentsErrorCode.ACCESS
    assert "private-path-sentinel" not in str(failure.value)


def test_invalid_word_entries_do_not_erase_readable_remarks_or_allow_export(tmp_path):
    campaign, dal = CampaignId(uuid4()), DalId(uuid4())
    revision = DocumentRevisionId(uuid4())
    path = tmp_path / "synthetic.docx"
    write_copy(
        path,
        "Commentaire lisible",
        extra_comments=(
            "<w:comment w:id='8' w:author='Alice'><w:p/></w:comment>"
            "<w:comment w:id='9'><w:p><w:r><w:t>Sans auteur</w:t></w:r></w:p></w:comment>"
            "<w:comment w:id='10' w:author='Alice'><w:p><w:r><w:t>Doublon</w:t></w:r></w:p>"
            "</w:comment>"
            "<w:comment w:id='10' w:author='Alice'><w:p><w:r><w:t>Autre</w:t></w:r></w:p>"
            "</w:comment>"
            "<w:comment w:id='11' w:author='Alice'><w:p><w:r><w:t>Réponse</w:t></w:r></w:p>"
            "</w:comment>"
        ),
    )
    store = SQLiteFindingStore(tmp_path / "review.db")
    service = ReviewFindings(
        store,
        store,
        lambda: datetime.now(UTC),
        lambda c, d: read_word_comments(path, c, d, revision),
    )
    store.save(
        ReviewFinding.create(
            campaign_id=campaign,
            dal_id=dal,
            revision_id=revision,
            reviewer=Reviewer("Relecteur"),
            created_at=datetime.now(UTC),
            text="Remarque locale",
            priority=None,
            jira_reference=None,
            anchor=None,
        )
    )
    with pytest.raises(PartialWordComments) as failure:
        service.list_for_dal(campaign, dal)
    assert failure.value.skipped == 4
    assert [f.text for f in failure.value.findings] == [
        "Remarque locale",
        "Commentaire lisible",
        "Réponse",
    ]
    destination = tmp_path / "incomplete.xlsx"
    with pytest.raises(PartialWordComments):
        service.export_dal(
            campaign_id=campaign,
            dal_id=dal,
            source_filename="DAL_V1.docx",
            destination=destination,
            writer=OpenpyxlReadingSheetWriter(),
        )
    assert not destination.exists()


def test_partial_export_consent_is_bound_to_the_actual_file_snapshot(tmp_path):
    campaign, dal = CampaignId(uuid4()), DalId(uuid4())
    revision = DocumentRevisionId(uuid4())
    source = tmp_path / "synthetic.docx"
    broken_comment = "<w:comment w:id='8' w:author='Alice'><w:p/></w:comment>"
    write_copy(source, "Commentaire lisible", extra_comments=broken_comment)
    store = SQLiteFindingStore(tmp_path / "review.db")
    service = ReviewFindings(
        store,
        store,
        lambda: datetime.now(UTC),
        lambda c, d: read_word_comments(source, c, d, revision),
    )
    with pytest.raises(PartialWordComments) as initial:
        service.list_for_dal(campaign, dal)
    output = tmp_path / "reading-sheet-partiel.xlsx"

    def export() -> Path:
        return service.export_dal(
            campaign_id=campaign,
            dal_id=dal,
            source_filename="DAL_V1.docx",
            destination=output,
            writer=OpenpyxlReadingSheetWriter(),
            confirmed_partial=initial.value.snapshot,
        )

    # The visible text and skipped count are unchanged, but the file is a different snapshot.
    with ZipFile(source, "a") as archive:
        archive.writestr("word/styles.xml", "<styles/>")
    with pytest.raises(PartialWordComments) as changed:
        export()
    assert changed.value.findings == initial.value.findings
    assert changed.value.skipped == initial.value.skipped
    assert changed.value.snapshot.file_sha256 != initial.value.snapshot.file_sha256
    assert not output.exists()

    write_copy(source, "Commentaire lisible")
    with pytest.raises(ValueError):
        export()
    assert not output.exists()
