from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from document_reviewer.review_campaign.api import CampaignId, DalId
from document_reviewer.review_findings.adapters.excel_exporter import OpenpyxlReadingSheetWriter
from document_reviewer.review_findings.adapters.sqlite_store import SQLiteFindingStore
from document_reviewer.review_findings.adapters.word_comments import (
    WordCommentsError,
    read_word_comments,
)
from document_reviewer.review_findings.application import ReviewFindings
from document_reviewer.review_findings.domain import FindingOrigin, FindingPriority, ReviewFinding
from document_reviewer.review_workspace.api import DocumentRevisionId

NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def write_copy(path: Path, text: str | None) -> None:
    marker_start = "<w:commentRangeStart w:id='7'/>" if text is not None else ""
    marker_end = "<w:commentRangeEnd w:id='7'/>" if text is not None else ""
    body = f"<w:p>{marker_start}<w:r><w:t>Passage</w:t></w:r>{marker_end}</w:p>"
    document = f"<w:document xmlns:w='{NS}'><w:body>{body}</w:body></w:document>"
    with ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
        if text is not None:
            content = f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
            metadata = "w:id='7' w:author='Alice' w:date='2026-12-04T08:00:00Z'"
            comment = f"<w:comment {metadata}>{content}</w:comment>"
            comments = f"<w:comments xmlns:w='{NS}'>{comment}</w:comments>"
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
    with pytest.raises(WordCommentsError):
        read_word_comments(path, campaign, dal, revision)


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
