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
