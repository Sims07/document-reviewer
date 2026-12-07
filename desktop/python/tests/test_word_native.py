from pathlib import Path

from document_reviewer.review_workspace.word_native_ui import NativeWordPane, select_word_window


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


def test_reattaches_only_the_same_detached_window(qtbot, tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    from document_reviewer.review_workspace.word_native_ui import DetachedWord

    pane = NativeWordPane(lambda: None, lambda: None)
    qtbot.addWidget(pane)
    path = tmp_path / "DAL fictif.docx"
    owner = (12, 21)
    marker = DetachedWord(path, 42, owner)
    pane.detached_for_minimize = marker
    observed: list[int] = []
    monkeypatch.setattr(pane, "attach", observed.append)
    monkeypatch.setitem(sys.modules, "pywintypes", SimpleNamespace(error=OSError))
    monkeypatch.setitem(
        sys.modules,
        "win32gui",
        SimpleNamespace(
            IsWindow=lambda handle: True,
            GetParent=lambda handle: 0,
            GetClassName=lambda handle: "OpusApp",
            GetWindowText=lambda handle: "DAL fictif - Word",
        ),
    )
    monkeypatch.setitem(
        sys.modules, "win32process", SimpleNamespace(GetWindowThreadProcessId=lambda handle: owner)
    )
    assert not pane.reattach_after_minimize(tmp_path / "Autre DAL.docx")
    assert pane.detached_for_minimize == marker
    assert pane.reattach_after_minimize(path)
    pane.timer.stop()
    assert pane.path == path
    assert observed == [42]
    assert pane.detached_for_minimize is None
    pane.detached_for_minimize = marker
    owner = (12, 22)
    assert not pane.reattach_after_minimize(path)
    assert observed == [42]


def test_an_opening_word_window_is_not_attached_while_minimized(qtbot, monkeypatch):
    import sys

    pane = NativeWordPane(lambda: None, lambda: None)
    qtbot.addWidget(pane)
    pane.showMinimized()
    qtbot.waitUntil(pane.isMinimized)
    monkeypatch.setitem(sys.modules, "win32gui", None)
    pane.poll()  # No native call or attachment should run while minimized.
    assert pane.open_paused_at is not None
    assert not pane.attached()


def test_detaching_for_minimize_does_not_close_or_save_the_original(qtbot, tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    from document_reviewer.review_workspace.word_native_ui import DetachedWord

    pane = NativeWordPane(lambda: None, lambda: None)
    qtbot.addWidget(pane)
    path = tmp_path / "DAL fictif.docx"
    path.write_bytes(b"synthetic DAL")
    pane.path = path
    pane.handle = 42
    calls: list[tuple[str, tuple[object, ...]]] = []

    def record(name):
        return lambda *args: calls.append((name, args))

    pane.foreign = SimpleNamespace(setParent=record("Qt parent"))
    pane.restore_placement = record("placement")
    monkeypatch.setitem(sys.modules, "pywintypes", SimpleNamespace(error=OSError))
    monkeypatch.setitem(
        sys.modules,
        "win32con",
        SimpleNamespace(
            GWL_STYLE=-16,
            GWL_EXSTYLE=-20,
            SWP_NOMOVE=2,
            SWP_NOSIZE=1,
            SWP_NOZORDER=4,
            SWP_FRAMECHANGED=32,
            SW_SHOW=5,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "win32gui",
        SimpleNamespace(
            IsWindow=lambda handle: True,
            GetWindowText=lambda handle: "DAL fictif - Word",
            SetParent=record("Windows parent"),
            SetWindowLong=record("style"),
            SetWindowPos=record("position"),
            ShowWindow=record("show"),
            GetParent=lambda handle: 0,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "win32process",
        SimpleNamespace(GetWindowThreadProcessId=lambda handle: (12, 21)),
    )
    with qtbot.waitSignal(pane.released, timeout=1000):
        assert pane.detach(for_minimize=True)
    assert pane.detached_for_minimize == DetachedWord(path, 42, (12, 21))
    assert not pane.attached()
    assert [name for name, _ in calls] == [
        "Qt parent",
        "Windows parent",
        "style",
        "style",
        "placement",
        "position",
        "show",
    ]
    assert path.read_bytes() == b"synthetic DAL"


def test_visible_word_check_distinguishes_closed_from_unavailable(qtbot, monkeypatch):
    import sys
    from types import SimpleNamespace

    from document_reviewer.review_workspace import word_native_ui

    pane = NativeWordPane(lambda: None, lambda: None)
    qtbot.addWidget(pane)
    monkeypatch.setattr(word_native_ui, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setitem(sys.modules, "pywintypes", SimpleNamespace(error=OSError))
    windows = [(1, "Other", "Fictif"), (2, "OpusApp", "DAL fictif - Word")]

    def enumerate_windows(*, visible_only):
        assert visible_only
        return windows

    monkeypatch.setattr(pane, "windows", enumerate_windows)
    assert pane.visible_word_open() is True
    windows.pop()
    assert pane.visible_word_open() is False

    def unavailable(*, visible_only):
        raise OSError("Accès synthétiquement indisponible")

    monkeypatch.setattr(pane, "windows", unavailable)
    assert pane.visible_word_open() is None


def test_external_word_close_releases_only_word(qtbot, monkeypatch, caplog):
    import logging
    import sys
    from types import SimpleNamespace

    from PySide6.QtWidgets import QVBoxLayout, QWidget

    window = QWidget()
    qtbot.addWidget(window)
    layout = QVBoxLayout(window)
    pane = NativeWordPane(lambda: None, lambda: None)
    layout.addWidget(pane)
    pane.handle = 42
    window.show()
    monkeypatch.setitem(sys.modules, "win32gui", SimpleNamespace(IsWindow=lambda _handle: False))
    with caplog.at_level(logging.INFO, logger="document_reviewer.diagnostics"):
        with qtbot.waitSignal(pane.released, timeout=1000):
            pane.poll()
    assert window.isVisible()
    assert not pane.attached()
    assert pane.reopen_action.isEnabled()
    assert caplog.messages[-3:] == [
        "word_native_window_lost",
        "word_native_container_released",
        "word_native_release_notified",
    ]


def test_separate_word_opens_original_without_host_or_close_target(qtbot, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from document_reviewer.review_workspace import word_native_ui

    pane = NativeWordPane(lambda: None, lambda: None)
    qtbot.addWidget(pane)
    source = tmp_path / "DAL fictif.docx"
    source.write_bytes(b"synthetic DAL")
    launched: list[str] = []
    monkeypatch.setattr(word_native_ui, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(word_native_ui.os, "startfile", launched.append, raising=False)

    def unexpected_native_operation(*_args, **_kwargs):
        raise AssertionError("A separate Word window must not be managed by the host")

    for name in ("open_document", "reattach_after_minimize", "windows", "attach"):
        monkeypatch.setattr(pane, name, unexpected_native_operation)

    pane.open_separately = True
    pane.start(source)
    assert launched == [str(source)]
    assert pane.opened_separately
    assert not pane.busy()
    assert pane.foreign is None and pane.container is None
    assert pane.save_close_target() is None
    assert pane.reopen_action.isEnabled()
    assert source.read_bytes() == b"synthetic DAL"


def test_failed_separate_launch_remains_retryable(qtbot, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from document_reviewer.review_workspace import word_native_ui

    pane = NativeWordPane(lambda: None, lambda: None)
    qtbot.addWidget(pane)
    source = tmp_path / "DAL fictif.docx"
    source.touch()

    def unavailable(_path):
        raise OSError("sensitive path")

    monkeypatch.setattr(word_native_ui, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(word_native_ui.os, "startfile", unavailable, raising=False)
    pane.open_separately = True
    pane.start(source)
    assert not pane.opened_separately
    assert pane.reopen_action.isEnabled()
    assert "Impossible d’ouvrir" in pane.message.text()
    assert "sensitive path" not in pane.message.text()
