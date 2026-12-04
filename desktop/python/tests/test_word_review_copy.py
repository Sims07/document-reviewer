from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from uuid import uuid4

import pytest

from document_reviewer.review_workspace.ports import DocumentError
from document_reviewer.review_workspace.word_copy import WordReviewCopyStore
from document_reviewer.review_workspace.word_native_ui import select_word_window
from tests.fixtures import synthetic_docx


def test_review_copy_is_scoped_and_never_replaces_existing_annotations(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "source.docx")
    content = source.read_bytes()
    fingerprint = sha256(content).hexdigest()
    store = WordReviewCopyStore(tmp_path / "copies", copyfile)
    campaign, dal, revision = uuid4(), uuid4(), uuid4()
    copy = store.prepare(source, campaign, dal, revision, fingerprint)
    synthetic_docx(copy, "<w:p><w:r><w:t>Edited copy</w:t></w:r></w:p>")
    changed = copy.read_bytes()
    assert store.prepare(source, campaign, dal, revision, fingerprint).read_bytes() == changed
    assert source.read_bytes() == content
    assert store.prepare(source, campaign, dal, uuid4(), fingerprint) != copy


def test_rejects_source_revision_mismatch(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "source.docx")
    store = WordReviewCopyStore(tmp_path / "copies", copyfile)
    with pytest.raises(DocumentError, match="révision"):
        store.prepare(source, uuid4(), uuid4(), uuid4(), "bad")


def test_only_selects_unique_new_word_window() -> None:
    windows = [(1, "OpusApp", "DR-test"), (2, "OpusApp", "DR-test"), (3, "Viewer", "DR-test")]
    assert select_word_window(windows, {1}, "DR-test") == 2
    assert select_word_window(windows, set(), "DR-test") is None
    assert select_word_window(windows, {1, 2}, "DR-test") is None
