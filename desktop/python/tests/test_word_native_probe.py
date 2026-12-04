from pathlib import Path
from zipfile import ZipFile

import pytest

from experiments.word_native import WORD_NS, count_comments, create_sample, matching_windows


def test_selects_only_new_word_window_for_unique_document() -> None:
    token = "DR-Word-B-test"
    windows = [
        (1, "OpusApp", token + " - Word"),
        (2, "OtherApp", token + " - Viewer"),
        (3, "OpusApp", "Unrelated - Word"),
        (4, "OpusApp", token + " - Word"),
    ]
    assert matching_windows(windows, {1}, token) == [4]
    assert matching_windows(windows, set(), token) == [1, 4]
    assert matching_windows(windows, {1, 4}, token) == []
    assert matching_windows(windows, set(), "") == []


def test_generated_sample_and_persisted_comments(tmp_path: Path) -> None:
    sample = tmp_path / "sample.docx"
    create_sample(sample)
    assert count_comments(sample) == 0
    with ZipFile(sample, "a") as archive:
        assert set(archive.namelist()) == {
            "[Content_Types].xml",
            "_rels/.rels",
            "word/document.xml",
        }
        archive.writestr(
            "word/comments.xml",
            f'<w:comments xmlns:w="{WORD_NS}"><w:comment w:id="0"/></w:comments>',
        )
    assert count_comments(sample) == 1
    with pytest.raises(FileExistsError):
        create_sample(sample)


def test_absent_or_corrupt_document(tmp_path: Path) -> None:
    sample = tmp_path / "sample.docx"
    assert count_comments(sample) is None
    sample.write_text("invalid", encoding="utf-8")
    assert count_comments(sample) is None
