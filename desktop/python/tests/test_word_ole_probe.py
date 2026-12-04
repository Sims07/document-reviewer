from pathlib import Path
from zipfile import ZipFile

import pytest

from experiments.word_ole import WORD_NS, count_comments, create_sample


def test_synthetic_document_is_local_and_has_no_comments(tmp_path: Path) -> None:
    sample = tmp_path / "sample.docx"
    create_sample(sample)
    with ZipFile(sample) as archive:
        assert set(archive.namelist()) == {
            "[Content_Types].xml",
            "_rels/.rels",
            "word/document.xml",
        }
        assert b"DAL fictif" in archive.read("word/document.xml")
    assert count_comments(sample) == 0
    with pytest.raises(FileExistsError):
        create_sample(sample)


def test_counts_persisted_comments(tmp_path: Path) -> None:
    sample = tmp_path / "sample.docx"
    create_sample(sample)
    with ZipFile(sample, "a") as archive:
        archive.writestr(
            "word/comments.xml",
            f'<w:comments xmlns:w="{WORD_NS}"><w:comment w:id="0"/>'
            '<w:comment w:id="1"/></w:comments>',
        )
    assert count_comments(sample) == 2


def test_missing_or_unreadable_document_is_not_zero(tmp_path: Path) -> None:
    sample = tmp_path / "sample.docx"
    assert count_comments(sample) is None
    sample.write_text("invalid", encoding="utf-8")
    assert count_comments(sample) is None
