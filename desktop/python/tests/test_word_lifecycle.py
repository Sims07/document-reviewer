from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from document_reviewer.review_workspace.word_lifecycle import _Document, _save_and_close


class _FakeDocuments:
    def __init__(self) -> None:
        self.items: list[_Document] = []

    @property
    def Count(self) -> int:
        return len(self.items)

    def Item(self, index: int) -> _Document:
        return self.items[index - 1]


class _FakeDocument:
    def __init__(self, path: Path, documents: _FakeDocuments) -> None:
        self.FullName = str(path)
        self.ReadOnly = False
        self.ProtectionType = -1
        self.Saved = False
        self.Application = SimpleNamespace(Documents=documents, BackgroundSavingStatus=0)
        self.actions: list[str] = []
        self.failure = ""
        documents.items.append(cast(_Document, self))

    def Save(self) -> None:
        self.actions.append("save")
        if self.failure == "save":
            raise RuntimeError("sensitive Office exception")
        self.Saved = self.failure != "dirty"

    def Close(self, *, SaveChanges: int) -> None:
        assert SaveChanges == -2
        self.actions.append("close")
        if self.failure == "close":
            raise RuntimeError("sensitive Office exception")
        if self.failure != "cancel":
            self.Application.Documents.items.remove(self)


class _FakeTarget:
    def __init__(self, native: _FakeDocument, stale_after: int = 0) -> None:
        self.native = native
        self.checks = 0
        self.stale_after = stale_after

    def is_current(self) -> bool:
        self.checks += 1
        return not self.stale_after or self.checks <= self.stale_after

    def document(self) -> _Document:
        return cast(_Document, self.native)


def _paths(tmp_path: Path) -> tuple[Path, Path]:
    wanted = tmp_path / "DAL.docx"
    other_folder = tmp_path / "other"
    other_folder.mkdir()
    other = other_folder / "DAL.docx"
    wanted.touch()
    other.touch()
    return wanted, other


def test_saves_and_closes_only_the_exact_document(tmp_path: Path) -> None:
    path, other = _paths(tmp_path)
    documents = _FakeDocuments()
    unrelated = _FakeDocument(other, documents)
    doc = _FakeDocument(path, documents)
    result = _save_and_close(_FakeTarget(doc), path)
    assert result.closed
    assert doc.actions == ["save", "close"]
    assert unrelated.actions == []
    assert documents.items == [unrelated]


def test_same_basename_in_another_folder_is_not_the_dal(tmp_path: Path) -> None:
    path, other = _paths(tmp_path)
    doc = _FakeDocument(other, _FakeDocuments())
    result = _save_and_close(_FakeTarget(doc), path)
    assert not result.closed
    assert not doc.actions


@pytest.mark.parametrize(("stale_after", "actions"), [(1, []), (2, ["save"])])
def test_rechecks_native_owner_before_both_mutations(
    tmp_path: Path,
    stale_after: int,
    actions: list[str],
) -> None:
    path, _ = _paths(tmp_path)
    doc = _FakeDocument(path, _FakeDocuments())
    result = _save_and_close(_FakeTarget(doc, stale_after=stale_after), path)
    assert not result.closed
    assert doc.actions == actions


@pytest.mark.parametrize("protected", [False, True])
def test_does_not_mutate_read_only_or_protected_document(tmp_path: Path, protected: bool) -> None:
    path, _ = _paths(tmp_path)
    doc = _FakeDocument(path, _FakeDocuments())
    doc.ReadOnly = not protected
    doc.ProtectionType = 1 if protected else -1
    result = _save_and_close(_FakeTarget(doc), path)
    assert not result.closed
    assert not doc.actions


def test_waits_until_background_save_has_completed(tmp_path: Path, monkeypatch) -> None:
    from document_reviewer.review_workspace import word_lifecycle

    path, _ = _paths(tmp_path)
    doc = _FakeDocument(path, _FakeDocuments())
    doc.Application.BackgroundSavingStatus = 1
    actions_at_wait = []

    def advance(_seconds):
        actions_at_wait.append(doc.actions.copy())
        doc.Application.BackgroundSavingStatus = 0

    monkeypatch.setattr(word_lifecycle.time, "sleep", advance)
    assert _save_and_close(_FakeTarget(doc), path).closed
    assert actions_at_wait == [["save"]]
    assert doc.actions == ["save", "close"]


@pytest.mark.parametrize("failure", ["save", "dirty", "close", "cancel"])
def test_failed_operation_does_not_report_dal_closed(tmp_path: Path, failure: str) -> None:
    path, _ = _paths(tmp_path)
    doc = _FakeDocument(path, _FakeDocuments())
    doc.failure = failure
    result = _save_and_close(_FakeTarget(doc), path)
    assert not result.closed
    assert result.message and "sensitive" not in result.message and str(path) not in result.message
    assert doc.actions == (["save"] if failure in ("save", "dirty") else ["save", "close"])


def _native_comment(
    *,
    author="Alice",
    body="#2 Vérifier ceci\r",
    excerpt="Passage visé",
    story=1,
    actions=None,
):
    def select():
        if actions is not None:
            actions.append("select")

    return SimpleNamespace(
        Author=author,
        Range=SimpleNamespace(Text=body),
        Scope=SimpleNamespace(Text=excerpt, StoryType=story, Select=select),
    )


def _navigate_native(path, *, comments, actions, current=True, saved=True, document_path=None):
    from document_reviewer.review_workspace.word_lifecycle import (
        WordCommentAnchor,
        _navigate_comment,
    )

    def scroll(scope, start):
        assert scope.Text == "Passage visé" and start is True
        actions.append("scroll")

    document = SimpleNamespace(
        FullName=str(document_path or path),
        Saved=saved,
        Application=SimpleNamespace(BackgroundSavingStatus=0),
        Comments=SimpleNamespace(Count=len(comments), Item=lambda i: comments[i - 1]),
    )
    window = SimpleNamespace(Document=document, ScrollIntoView=scroll)
    target = SimpleNamespace(is_current=lambda: current, window=lambda: window)
    anchor = WordCommentAnchor("Alice", "#2 Vérifier ceci", "Passage visé")
    return _navigate_comment(target, path, anchor)


def test_selects_only_the_exact_native_comment_scope(tmp_path):
    path, _ = _paths(tmp_path)
    actions = []
    comments = [
        _native_comment(author="Bob"),
        _native_comment(body="#3 Vérifier ceci"),
        _native_comment(excerpt="Un autre passage"),
        _native_comment(story=2),
        _native_comment(actions=actions),
    ]
    assert _navigate_native(path, comments=comments, actions=actions) == ""
    assert actions == ["scroll", "select"]


@pytest.mark.parametrize("reason", ["duplicate", "absent", "other_document", "dirty", "stale"])
def test_does_not_move_in_word_if_passage_identity_is_uncertain(tmp_path, reason):
    path, other = _paths(tmp_path)
    actions = []
    comments = [_native_comment(actions=actions)]
    if reason == "duplicate":
        comments.append(_native_comment())
    elif reason == "absent":
        comments = [_native_comment(excerpt="Passage visé ailleurs")]
    result = _navigate_native(
        path,
        comments=comments,
        actions=actions,
        current=reason != "stale",
        saved=reason != "dirty",
        document_path=other if reason == "other_document" else path,
    )
    assert result
    assert actions == []
