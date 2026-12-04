import hashlib
import io
import json
import subprocess
from http.client import HTTPMessage
from pathlib import Path
from ssl import SSLCertVerificationError
from threading import Event
from urllib.error import HTTPError, URLError
from zipfile import ZipFile

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMainWindow, QPlainTextEdit

from document_reviewer.updates import adapters
from document_reviewer.updates.api import Release, UpdateCheckError
from document_reviewer.updates.ui import UpdatePanel
from launcher import activate, load_active
from package_desktop import build

NAME = "document-reviewer-python-1.2.3.zip"
URL = f"https://github.com/Sims07/document-reviewer/releases/download/desktop-build-8/{NAME}"


def release_data() -> dict:
    return {
        "tag_name": "desktop-build-8",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": NAME,
                "size": 42,
                "digest": "sha256:" + "a" * 64,
                "browser_download_url": URL,
            }
        ],
    }


def test_release_is_monotone_and_verified():
    data = release_data()
    release = adapters.parse_release(data, 7)
    assert release == Release(8, "1.2.3", URL, "a" * 64, 42)
    assert adapters.parse_release(data, 8) is None
    data["assets"][0]["digest"] = None
    with pytest.raises(ValueError):
        adapters.parse_release(data, 7)
    data = release_data()
    data["assets"][0]["browser_download_url"] = "https://example.invalid/package.zip"
    with pytest.raises(ValueError):
        adapters.parse_release(data, 7)


def test_check_reads_static_manifest(monkeypatch):
    data = release_data()
    data["body"] = "Nouveautés"

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == (
                "https://github.com/Sims07/document-reviewer/releases/latest/download/update.json"
            )
            assert request.get_header("Accept") == "application/json"
            return io.BytesIO(json.dumps(data).encode("utf-8"))

    monkeypatch.setattr(adapters, "build_opener", lambda *_: Opener())
    assert adapters.check_release(7) == Release(8, "1.2.3", URL, "a" * 64, 42, "Nouveautés")
    assert adapters.check_release(8) is None


def test_release_carries_notes_and_accepts_older_metadata(tmp_path):
    data = release_data()
    data["body"] = "  Nouveautés de la version  "
    assert adapters.parse_release(data, 7).notes == "Nouveautés de la version"
    (tmp_path / "build.json").write_text('{"build": 7}', encoding="utf-8")
    assert adapters.read_build_metadata(tmp_path) == (7, "")
    (tmp_path / "build.json").write_text('{"build": 7, "version": "1.2.3"}', encoding="utf-8")
    assert adapters.read_build_metadata(tmp_path) == (7, "1.2.3")


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (HTTPError(URL, 403, "synthetic", HTTPMessage(), None), "Accès à GitHub refusé"),
        (HTTPError(URL, 429, "synthetic", HTTPMessage(), None), "Limite de requêtes"),
        (URLError(SSLCertVerificationError("synthetic")), "Connexion sécurisée"),
        (URLError(TimeoutError("synthetic")), "délai prévu"),
        (URLError("synthetic"), "Connexion à GitHub impossible"),
        (ValueError("synthetic"), "Publication GitHub invalide"),
    ],
)
def test_update_check_reports_a_safe_reason(monkeypatch, failure, message):
    class Opener:
        def open(self, request, timeout):
            raise failure

    monkeypatch.setattr(adapters, "build_opener", lambda *_: Opener())
    with pytest.raises(UpdateCheckError, match=message) as error:
        adapters.check_release(7)
    assert "synthetic" not in str(error.value)


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com",
        "https://github.com.example.invalid",
        "https://github.com@example.invalid",
        "https://user@github.com",
        "https://github.com:444",
        "file:///tmp/package.zip",
    ],
)
def test_redirect_allowlist(url):
    assert not adapters.allowed_url(url)
    assert adapters.allowed_url("https://release-assets.githubusercontent.com/asset")


@pytest.mark.parametrize(
    "entry",
    [
        "../escape.py",
        "document-reviewer-python-1.2.3/../escape.py",
        "document-reviewer-python-1.2.3/document_reviewer/NUL.py",
        "document-reviewer-python-1.2.3/.venv/file.py",
        "document-reviewer-python-1.2.3/reviews.sqlite3",
    ],
)
def test_archive_rejects_unsafe_entries(tmp_path, entry):
    archive = tmp_path / "unsafe.zip"
    with ZipFile(archive, "w") as out:
        out.writestr(entry, "synthetic")
    target = tmp_path / "target"
    with pytest.raises(ValueError):
        adapters.extract_verified(archive, target, Release(8, "1.2.3", URL, "", 42), Event())
    assert not target.exists()


def test_stage_verifies_bytes_and_extracts_real_package(tmp_path, monkeypatch):
    archive = build(tmp_path / "output", 8)
    payload = archive.read_bytes()
    version = archive.stem.removeprefix("document-reviewer-python-")
    release = Release(8, version, URL, hashlib.sha256(payload).hexdigest(), len(payload))

    class Opener:
        def open(self, request, timeout):
            return io.BytesIO(payload)

    monkeypatch.setattr(adapters, "build_opener", lambda *_: Opener())
    root = tmp_path / "installed"
    root.mkdir()
    with pytest.raises(ValueError, match="SHA-256"):
        adapters.stage_release(root, Release(8, version, URL, "0" * 64, len(payload)), Event())
    assert not (root / ".pending-update").exists()
    cancel = Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        adapters.stage_release(root, release, cancel)
    assert not (root / ".pending-update").exists()
    adapters.stage_release(root, release, Event())
    assert (root / ".pending-update").read_text(encoding="ascii") == "8"
    assert adapters.read_build(root / ".versions" / "8") == 8
    assert (root / ".versions" / "8" / "document_reviewer" / "__main__.py").is_file()


def installed_pair(root: Path) -> Path:
    candidate = root / ".versions" / "8"
    candidate.mkdir(parents=True)
    for path, number in ((root, 7), (candidate, 8)):
        (path / "build.json").write_text(json.dumps({"build": number}), encoding="ascii")
        (path / "requirements.lock").write_text("identical", encoding="ascii")
    return candidate


def test_activation_failure_keeps_previous_build(tmp_path, monkeypatch):
    installed_pair(tmp_path)

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        activate(tmp_path, tmp_path, tmp_path / ".venv", 8)
    assert load_active(tmp_path) == (tmp_path, tmp_path / ".venv")


def test_activation_reuses_unchanged_environment(tmp_path, monkeypatch):
    candidate = installed_pair(tmp_path)
    calls = []

    def succeeds(*args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(subprocess, "run", succeeds)
    activate(tmp_path, tmp_path, tmp_path / ".venv", 8)
    assert len(calls) == 1
    assert calls[0][0][0][-1] == "--smoke"
    assert load_active(tmp_path) == (candidate, tmp_path / ".venv")


def test_update_panel_displays_versions_and_notes_before_downloading(qtbot, monkeypatch):
    app = QApplication.instance()
    window = QMainWindow()
    qtbot.addWidget(window)
    release = Release(8, "1.2.3", URL, "a" * 64, 42, "Nouveautés")
    downloads = []
    panel = UpdatePanel(
        app, window, 7, lambda: release, lambda *_: downloads.append(1), version="1.2.2"
    )
    window.statusBar().addPermanentWidget(panel)
    qtbot.waitUntil(lambda: panel.worker is None and panel.release is release)
    assert panel.button.text() == "Voir la mise à jour"
    assert panel.label.text() == "1.2.3 (build 8) disponible"

    def cancel(dialog):
        versions = dialog.findChild(QLabel).text()
        assert "1.2.2 (build 7)" in versions
        assert "1.2.3 (build 8)" in versions
        assert dialog.findChild(QPlainTextEdit).toPlainText() == "Nouveautés"
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", cancel)
    qtbot.mouseClick(panel.button, Qt.MouseButton.LeftButton)
    assert downloads == []


def test_update_panel_can_retry_failure(qtbot):
    app = QApplication.instance()
    window = QMainWindow()
    qtbot.addWidget(window)

    def fail():
        raise UpdateCheckError("Accès à GitHub refusé.")

    panel = UpdatePanel(app, window, 7, fail, lambda *_: None)
    window.statusBar().addPermanentWidget(panel)
    qtbot.waitUntil(lambda: panel.label.property("state") == "error")
    assert panel.button.isEnabled()
    assert panel.button.text() == "Rechercher une mise à jour"
    assert panel.label.text() == "Accès à GitHub refusé."


def test_prepared_update_waits_for_word_and_keeps_archive_on_failure(qapp, qtbot, monkeypatch):
    window = QMainWindow()
    qtbot.addWidget(window)
    events = []
    callbacks = []

    def prepare_restart(proceed, blocked):
        callbacks.append((proceed, blocked))

    panel = UpdatePanel(
        qapp,
        window,
        7,
        lambda: None,
        lambda *_: events.append("download"),
        "success",
        prepare_restart=prepare_restart,
    )
    quit_on_last = qapp.quitOnLastWindowClosed()
    monkeypatch.setattr(window, "close", lambda: events.append("close") or True)
    monkeypatch.setattr(qapp, "exit", lambda *_: events.append("exit"))
    panel.ready = True
    panel.button.setText("Redémarrer et installer")
    try:
        panel.activate()
        panel.activate()
        assert len(callbacks) == 1
        assert not panel.button.isEnabled()
        assert events == []
        callbacks[0][1]("Word a refusé l’enregistrement.")
        assert panel.label.text() == "Word a refusé l’enregistrement."
        assert panel.ready
        assert panel.button.isEnabled()
        assert panel.button.text() == "Redémarrer et installer"
        panel.activate()
        assert len(callbacks) == 2
        callbacks[1][0]()
        assert events == ["close", "exit"]
    finally:
        qapp.setQuitOnLastWindowClosed(quit_on_last)
