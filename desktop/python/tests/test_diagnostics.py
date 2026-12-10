import logging

import pytest

from document_reviewer.diagnostics import export_diagnostics, local_diagnostics


def test_diagnostics_allowlist_and_previous_session(tmp_path):
    directory = tmp_path / "diagnostics"
    directory.mkdir()
    (directory / "session-active").touch()
    with local_diagnostics(directory) as available:
        assert available
        logger = logging.getLogger("document_reviewer.diagnostics")
        logger.warning("web_renderer_exit reason=%d code=%d", 2, -1)
        logger.warning("web_js_warning")
        logger.info("window_minimized word=attached")
        logger.info("window_minimized word=synthetic-secret")
        logger.info("window_close_requested word=attached")
        logger.info("window_close_requested word=separate_mode source=qt_spontaneous")
        logger.info("window_close_requested word=inactive source=synthetic-secret")
        logger.info("gui_loop_entered")
        logger.info("gui_about_to_quit")
        logger.info("gui_loop_returned code=%d", 42)
        logger.info("gui_loop_returned code=synthetic-secret")
        logger.info("word_native_window_lost")
        logger.info("word_native_release_notified synthetic-secret")
        logger.error("https://example.invalid/?token=synthetic-secret")
    assert not (directory / "session-active").exists()
    log = directory / "diagnostics.log"
    assert "synthetic-secret" not in log.read_text(encoding="utf-8")
    with log.open("a", encoding="utf-8") as stream:
        stream.write("2026-01-01 10:00:00,000 synthetic-secret\n")
    destination = tmp_path / "export.txt"
    export_diagnostics(directory, destination)
    text = destination.read_text(encoding="utf-8")
    assert "previous_session_interrupted" in text
    assert "session_closed" in text
    assert "window_minimized word=attached" in text
    assert "window_close_requested word=attached" in text
    assert "window_close_requested word=separate_mode source=qt_spontaneous" in text
    assert "gui_loop_entered" in text
    assert "gui_about_to_quit" in text
    assert "gui_loop_returned code=42" in text
    assert "word_native_window_lost" in text
    assert "web_renderer_exit reason=2 code=-1" in text
    assert "synthetic-secret" not in text
    with pytest.raises(ValueError):
        export_diagnostics(directory, log)


def test_failed_session_keeps_marker(tmp_path):
    with pytest.raises(RuntimeError), local_diagnostics(tmp_path):
        raise RuntimeError("synthetic-secret")
    assert (tmp_path / "session-active").exists()
    text = (tmp_path / "diagnostics.log").read_text(encoding="utf-8")
    assert "python_exception" in text
    assert "synthetic-secret" not in text


def test_mechanism_records_chained_exception_and_not_values(tmp_path):
    import json
    from types import FunctionType

    from document_reviewer.diagnostics import export_python_trace

    # Synthetic frames demonstrate that neither filenames nor values are persisted.
    def raise_python_error():
        try:
            raise OSError(13, "synthetic-token", r"C:\private\document.docx")
        except OSError as cause:
            raise RuntimeError("https://example.invalid/?access_token=synthetic-secret") from cause

    function = FunctionType(
        raise_python_error.__code__.replace(co_filename=r"C:\private\source-private.py"),
        {"__name__": "document_reviewer.synthetic"},
    )
    with pytest.raises(RuntimeError), local_diagnostics(tmp_path):
        function()
    journal = tmp_path / "python-errors.log"
    raw = journal.read_text(encoding="utf-8")
    assert '"type": "RuntimeError"' in raw
    assert '"type": "PermissionError"' in raw
    assert '"errno": 13' in raw
    assert "raise_python_error" in raw
    assert not any(
        term in raw
        for term in (
            "synthetic-secret",
            "synthetic-token",
            "C:",
            "document.docx",
            "source-private.py",
        )
    )
    record = json.loads(raw.split(" ", 2)[2])
    record["chain"][0]["frames"][0][0] = "https://example.invalid/edited-secret"
    forged = raw.split(" ", 2)[:2] + [json.dumps(record)]
    with journal.open("a", encoding="utf-8") as file:
        file.write(" ".join(forged) + "\n")

    destination = tmp_path / "trace.txt"
    assert export_python_trace(tmp_path, destination)
    exported = destination.read_text(encoding="utf-8")
    assert "raised: builtins.RuntimeError" in exported
    assert "cause: builtins.PermissionError errno=13" in exported
    assert "document_reviewer.synthetic.raise_python_error:" in exported
    assert "edited-secret" not in exported
    assert "source-private.py" not in exported
    with pytest.raises(ValueError):
        export_python_trace(tmp_path, journal)
    with pytest.raises(ValueError):
        export_diagnostics(tmp_path, journal)


def test_main_startup_exception_is_persisted_before_qt_initialization(tmp_path, monkeypatch):
    from document_reviewer import __main__ as desktop_entry
    from document_reviewer.diagnostics import export_python_trace

    def fail_gui(*_args, **_kwargs):
        raise ImportError("private synthetic import message")

    monkeypatch.setattr("sys.argv", ["document_reviewer"])
    monkeypatch.setattr(
        desktop_entry, "default_database_path", lambda: tmp_path / "reviews.sqlite3"
    )
    monkeypatch.setattr(desktop_entry, "run_gui", fail_gui)
    with pytest.raises(ImportError):
        desktop_entry.main()
    path = tmp_path / "export.txt"
    assert export_python_trace(tmp_path / "diagnostics", path)
    text = path.read_text(encoding="utf-8")
    assert "startup_or_main" in text
    assert "document_reviewer.__main__.main:" in text
    assert "ImportError" in text
    assert "private synthetic" not in text


def test_qt_callback_and_python_thread_use_hooks(qtbot, tmp_path):
    import sys
    import threading

    from PySide6.QtCore import QTimer

    from document_reviewer.diagnostics import export_python_trace

    def fail_qt():
        raise ValueError("qt-private-url")

    def fail_thread():
        raise LookupError("thread-private-token")

    original = sys.excepthook, threading.excepthook, sys.unraisablehook
    with local_diagnostics(tmp_path) as enabled:
        assert enabled
        thread = threading.Thread(target=fail_thread, name="thread-private-name")
        thread.start()
        thread.join()
        QTimer.singleShot(0, fail_qt)
        qtbot.waitUntil(
            lambda: '"scope": "callback"'
            in (tmp_path / "python-errors.log").read_text(encoding="utf-8")
        )
    assert (sys.excepthook, threading.excepthook, sys.unraisablehook) == original
    destination = tmp_path / "export.txt"
    assert export_python_trace(tmp_path, destination)
    text = destination.read_text(encoding="utf-8")
    assert "builtins.ValueError" in text
    assert "builtins.LookupError" in text
    assert "threading.run:" in text
    assert "-private-" not in text


def test_no_python_export_when_an_abrupt_previous_session_has_no_exception(tmp_path):
    from document_reviewer.diagnostics import export_python_trace

    (tmp_path / "session-active").touch()
    destination = tmp_path / "export.txt"
    with local_diagnostics(tmp_path):
        assert not export_python_trace(tmp_path, destination)
    assert not destination.exists()


@pytest.mark.parametrize("sink_available", [True, False])
def test_handled_exception_prints_safe_stack_even_without_sink(tmp_path, capsys, sink_available):
    from document_reviewer.diagnostics import export_python_trace, record_handled_exception

    directory = tmp_path / "diagnostics"
    if not sink_available:
        directory.touch()
    with local_diagnostics(directory) as enabled:
        assert enabled is sink_available
        try:
            raise OSError(13, "https://example.invalid/?token=SYNTHETIC_SECRET", "private.docx")
        except OSError as error:
            record_handled_exception(error, operation="word_open")
            record_handled_exception(error, operation="SYNTHETIC_SECRET")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "handled/word_open" in captured.err
    assert "builtins.PermissionError errno=13" in captured.err
    assert "SYNTHETIC_SECRET" not in captured.err
    assert "private.docx" not in captured.err
    destination = tmp_path / "trace.txt"
    assert export_python_trace(directory, destination) is sink_available
    if sink_available:
        report = destination.read_text(encoding="utf-8")
        assert "handled/word_open" in report
        assert "SYNTHETIC_SECRET" not in report


def test_global_startup_exception_reaches_stderr_without_log_directory(tmp_path, capsys):
    unavailable = tmp_path / "diagnostics"
    unavailable.touch()
    with pytest.raises(RuntimeError, match="private.docx"), local_diagnostics(unavailable):
        raise RuntimeError("private.docx")
    output = capsys.readouterr().err
    assert "startup_or_main" in output
    assert "builtins.RuntimeError" in output
    assert "private.docx" not in output
