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
from document_reviewer.review_findings.domain import FindingOrigin, FindingPriority
from document_reviewer.review_workspace.api import DocumentRevisionId

NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def write_copy(path: Path, text: str | None) -> None:
    with ZipFile(path, "w") as archive:
        marker_start = '<w:commentRangeStart w:id="7"/>' if text is not None else ""
        marker_end = '<w:commentRangeEnd w:id="7"/>' if text is not None else ""
        archive.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{NS}"><w:body><w:p>{marker_start}'
            f'<w:r><w:t>Passage</w:t></w:r>{marker_end}</w:p></w:body></w:document>',
        )
        if text is not None:
            archive.writestr(
                "word/comments.xml",
                f'<w:comments xmlns:w="{NS}"><w:comment w:id="7" w:author="Alice" '
                'w:date="2026-12-04T08:00:00Z"><w:p><w:r>'
                f'<w:t>{text}</w:t></w:r></w:p></w:comment></w:comments>',
            )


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
        assert {workbook["Detail"].cell(row=i, column=10).value for i in (2, 3)} == {
            "Remarque locale",
            "Nouveau texte",
        }
    finally:
        workbook.close()
    write_copy(path, None)
    assert len(service.list_for_dal(campaign, dal)) == 1
    assert len(store.list_for_dal(campaign, dal)) == 1


def test_corrupt_word_copy_does_not_export_empty_report(tmp_path: Path) -> None:
    path = tmp_path / "copy.docx"
    path.write_bytes(b"not a zip")
    with pytest.raises(WordCommentsError):
        read_word_comments(path, CampaignId(uuid4()), DalId(uuid4()), DocumentRevisionId(uuid4()))
