import os
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

from experiments.word_native import (
    WORD_NS,
    attachment_confirmed,
    count_comments,
    create_sample,
    has_visible_word_window,
    matching_windows,
)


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


def test_hidden_office_window_does_not_block_probe() -> None:
    windows = [(1, "OpusApp", ""), (2, "OtherApp", "Visible")]
    assert not has_visible_word_window(windows, {2})
    assert has_visible_word_window(windows, {1, 2})
    assert matching_windows([(1, "OpusApp", "DR-Word-B-test")], {1}, "DR-Word-B-test") == []


def test_attachment_can_be_confirmed_by_same_native_root() -> None:
    assert attachment_confirmed(True, 12, 34)
    assert attachment_confirmed(False, 34, 34)
    assert not attachment_confirmed(False, 12, 34)
    assert not attachment_confirmed(False, 0, 0)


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


@pytest.mark.skipif(sys.platform != "win32", reason="Native probe requires Windows")
def test_standalone_probe_starts_without_installed_application(tmp_path: Path) -> None:
    source = Path(__file__).resolve().parents[1] / "experiments" / "word_native.py"
    script = tmp_path / source.name
    shutil.copyfile(source, script)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, str(script), "--smoke"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
