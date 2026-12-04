from pathlib import Path

from document_reviewer.review_workspace.word_native_ui import (
    NativeWordPane,
    select_word_window,
)


def test_only_selects_unique_new_word_window() -> None:
    windows = [
        (1, "OpusApp", "DAL-test - Word"),
        (2, "OpusApp", "DAL-test.docx - Word"),
        (3, "Viewer", "DAL-test"),
        (4, "OpusApp", "DAL-test-v2 - Word"),
    ]
    assert select_word_window(windows, {1}, "DAL-test") == 2
    assert select_word_window(windows, set(), "DAL-test") is None
    assert select_word_window(windows, {1, 2}, "DAL-test") is None


def test_native_start_passes_original_path(qtbot, tmp_path, monkeypatch) -> None:
    from document_reviewer.review_workspace import word_native_ui

    source = tmp_path / "DAL original.docx"
    source.write_bytes(b"synthetic content delegated to Word")
    opened: list[Path] = []
    pane = NativeWordPane(lambda: None, lambda: None)
    qtbot.addWidget(pane)
    monkeypatch.setattr(word_native_ui.sys, "platform", "win32")
    monkeypatch.setattr(pane, "open_document", opened.append)
    pane.start(source)
    assert opened == [source]
    assert list(tmp_path.iterdir()) == [source]
    assert source.read_bytes() == b"synthetic content delegated to Word"
