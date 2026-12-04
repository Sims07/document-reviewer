import json
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript
from PySide6.QtWidgets import QDialog, QLineEdit, QMessageBox, QWidget

from document_reviewer.review_workspace import credential_store
from document_reviewer.review_workspace.credential_store import WindowsConfluenceCredentialStore
from document_reviewer.review_workspace.login_form import can_reuse_login, login_scope, login_script
from document_reviewer.review_workspace.ports import CredentialStoreError, LoginScope, SourceLogin
from document_reviewer.review_workspace.source_login_ui import SourceLoginControls


def test_scope_keeps_https_host_port_and_path_but_not_sso_parameters() -> None:
    url = "https://login.example.invalid:8443/login.action?ticket=synthetic#ignored"
    assert login_scope(url) == LoginScope("https://login.example.invalid:8443", "/login.action")
    assert login_scope("http://login.example.invalid/login.action") is None
    assert login_scope("https://user@login.example.invalid/login.action") is None
    assert login_scope("https://login.example.invalid/login.action;id=synthetic") is None
    assert login_scope("https://login.example.invalid/login.action%3Bid=synthetic") is None


def test_windows_vault_roundtrip_uses_local_persistence_and_handles_absence(monkeypatch) -> None:
    stored: dict[str, object] = {}

    class VaultError(Exception):
        winerror = 1168

    def write(entry: dict[str, object]) -> None:
        blob = entry["CredentialBlob"]
        assert isinstance(blob, str)  # CredWrite b311 rejects bytes.
        stored[entry["TargetName"]] = {**entry, "CredentialBlob": blob.encode("utf-16-le")}
        assert entry["Persist"] == 2

    def read(target: str, kind: int) -> object:
        assert kind == 1
        if target not in stored:
            raise VaultError
        return stored[target]

    def delete(target: str, kind: int) -> None:
        read(target, kind)
        del stored[target]

    monkeypatch.setitem(sys.modules, "pywintypes", SimpleNamespace(error=VaultError))
    monkeypatch.setitem(
        sys.modules,
        "win32cred",
        SimpleNamespace(
            CredRead=read,
            CredWrite=write,
            CredDelete=delete,
            CRED_TYPE_GENERIC=1,
            CRED_PERSIST_LOCAL_MACHINE=2,
        ),
    )
    vault = WindowsConfluenceCredentialStore()
    assert vault.load() is None
    scope = LoginScope("https://login.example.invalid", "/login.action")
    login = SourceLogin(scope, "synthetic-user", "synthetic-password")
    assert "synthetic-password" not in repr(login)
    vault.save(login)
    assert vault.load() == login
    legacy = {
        "scope": {"origin": scope.origin, "path": scope.path},
        "username": login.username,
        "password": login.password,
    }
    write(
        {"TargetName": credential_store._TARGET, "Persist": 2, "CredentialBlob": json.dumps(legacy)}
    )
    assert vault.load() == login
    automatic_login = SourceLogin(scope, login.username, login.password, auto_submit=True)
    vault.save(automatic_login)
    assert vault.load() == automatic_login
    vault.save(login)
    with pytest.raises(CredentialStoreError):
        vault.save(SourceLogin(scope, "x", "é" * 2560))
    assert vault.load() == login
    vault.forget()
    vault.forget()
    assert vault.load() is None


def _evaluate(qtbot, page: QWebEnginePage, script: str, world: int = 0):
    replies: list[object] = []
    page.runJavaScript(script, world, replies.append)
    qtbot.waitUntil(lambda: len(replies) == 1, timeout=5000)
    return replies[0]


@pytest.mark.parametrize(
    ("address", "action", "options", "fields", "should_fill"),
    [
        ("https://login.example.invalid/login.action", "/authenticate", "", "", True),
        ("https://login.example.invalid/other.action", "/authenticate", "", "", False),
        ("https://other.example.invalid/login.action", "/authenticate", "", "", False),
        (
            "https://login.example.invalid/login.action",
            "https://other.example.invalid/submit",
            "",
            "",
            False,
        ),
        (
            "https://login.example.invalid/login.action",
            "/authenticate",
            'autocomplete="off"',
            "",
            False,
        ),
        (
            "https://login.example.invalid/login.action",
            "/authenticate",
            "",
            '<input type="password" name="confirm">',
            False,
        ),
    ],
)
def test_autofill_stays_on_the_exact_visible_https_form(
    qtbot, qapp, address: str, action: str, options: str, fields: str, should_fill: bool
) -> None:
    page = QWebEnginePage(qapp)
    html = (
        f'<form method="post" action="{action}" {options} '
        "onsubmit=\"document.body.dataset.submitted='yes'; return false\">"
        '<input type="text" name="os_username">'
        '<input type="password" name="os_password">'
        f"{fields}<input type='submit'></form>"
    )
    load_address = QUrl(address)
    with qtbot.waitSignal(page.loadFinished, timeout=5000) as loaded:
        page.setHtml(html, load_address)
    assert loaded.args == [True]
    scope = LoginScope("https://login.example.invalid", "/login.action")
    login = SourceLogin(scope, "synthetic-user", 'synthetic-"><password')
    world = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
    try:
        assert _evaluate(qtbot, page, "window.isSecureContext") is True
        assert _evaluate(qtbot, page, login_script(scope), world) is should_fill
        if should_fill:
            _evaluate(qtbot, page, "document.querySelector('[name=os_username]').value = 'other'")
            assert _evaluate(qtbot, page, login_script(scope, login), world) is False
            _evaluate(qtbot, page, "document.querySelector('[name=os_username]').value = ''")
        assert _evaluate(qtbot, page, login_script(scope, login), world) is should_fill
        assert _evaluate(qtbot, page, "document.querySelector('[name=os_password]').value") == (
            login.password if should_fill else ""
        )
        assert _evaluate(qtbot, page, "document.body.hasAttribute('data-submitted')") is False
        assert _evaluate(qtbot, page, login_script(scope, login), world) is False
    finally:
        with qtbot.waitSignal(page.destroyed, timeout=5000):
            page.deleteLater()


def test_login_script_never_fills_an_otp_field(qtbot, qapp) -> None:
    scope = LoginScope("https://login.example.invalid", "/login.action")
    page = QWebEnginePage(qapp)
    html = (
        '<form method="post" action="/challenge">'
        '<input type="text" name="os_username">'
        '<input type="password" name="password" autocomplete="one-time-code"></form>'
    )
    try:
        with qtbot.waitSignal(page.loadFinished, timeout=5000) as loaded:
            page.setHtml(html, QUrl(scope.origin + scope.path))
        assert loaded.args == [True]
        login = SourceLogin(scope, "synthetic-user", "synthetic-password")
        assert _evaluate(qtbot, page, login_script(scope, login)) is False
        assert _evaluate(qtbot, page, "document.querySelector('[name=password]').value") == ""
    finally:
        with qtbot.waitSignal(page.destroyed, timeout=5000):
            page.deleteLater()


def test_atlassian_alias_never_crosses_https_origin_or_application_path() -> None:
    saved = LoginScope("https://login.example.invalid", "/wiki/login.action")
    assert can_reuse_login(saved, LoginScope(saved.origin, "/wiki/dologin.action"))
    assert not can_reuse_login(saved, LoginScope("https://other.example.invalid", saved.path))
    assert not can_reuse_login(saved, LoginScope(saved.origin, "/other/dologin.action"))
    assert not can_reuse_login(saved, LoginScope(saved.origin, "/wiki/edit.action"))


@pytest.mark.parametrize(
    ("action", "username", "should_fill"),
    [
        ("/wiki/dologin.action", "os_username", True),
        ("/other/dologin.action", "os_username", False),
        ("/wiki/dologin.action", "username", False),
    ],
)
def test_atlassian_form_is_rechecked_after_address_changes(
    qtbot, qapp, action, username, should_fill
):
    saved = LoginScope("https://login.example.invalid", "/wiki/login.action")
    current = LoginScope(saved.origin, "/wiki/dologin.action")
    page = QWebEnginePage(qapp)
    html = (
        f'<form method="post" action="{action}">'
        f'<input type="text" name="{username}">'
        '<input type="password" name="os_password"></form>'
    )
    try:
        with qtbot.waitSignal(page.loadFinished, timeout=5000) as loaded:
            page.setHtml(html, QUrl(current.origin + current.path + "?destination=synthetic"))
        assert loaded.args == [True]
        login = SourceLogin(saved, "synthetic-user", "synthetic-secret")
        world = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
        assert _evaluate(qtbot, page, login_script(current, login), world) is should_fill
    finally:
        with qtbot.waitSignal(page.destroyed, timeout=5000):
            page.deleteLater()


@pytest.mark.parametrize("kept", [True, False])
def test_save_confirmation_requires_readback_from_windows(qtbot, monkeypatch, kept):
    owner = QWidget()
    qtbot.addWidget(owner)
    scope = LoginScope("https://login.example.invalid", "/wiki/login.action")
    page = object()
    written = []
    notices = []
    fills = []
    warnings = []
    vault = SimpleNamespace(save=written.append, load=lambda: written[-1] if kept else None)
    controls = SourceLoginControls(owner, lambda: None, vault, lambda: notices.append(True))
    monkeypatch.setattr(controls, "_active", lambda: (page, scope))
    monkeypatch.setattr(controls, "_warning", warnings.append)
    monkeypatch.setattr(controls, "fill", lambda: fills.append(True))

    def accept(dialog):
        username, password = dialog.findChildren(QLineEdit)
        username.setText("synthetic-user")
        password.setText("synthetic-secret")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", accept)
    controls._prompt_and_save(page, scope)
    assert len(written) == 1
    assert (not warnings) == kept
    assert bool(notices) == bool(fills) == kept


def test_prefill_distinguishes_empty_vault_from_different_address(qtbot, monkeypatch):
    owner = QWidget()
    qtbot.addWidget(owner)
    scope = LoginScope("https://login.example.invalid", "/wiki/login.action")
    wrong = SourceLogin(
        LoginScope("https://other.example.invalid", scope.path),
        "synthetic-user",
        "synthetic-secret",
    )
    scripts = []
    warnings = []
    entries = [None, wrong]

    def run(script, world, callback):
        scripts.append(script)
        callback(True)  # The current page contains a recognized password form.

    page = SimpleNamespace(runJavaScript=run)
    vault = SimpleNamespace(load=lambda: entries.pop(0))
    controls = SourceLoginControls(owner, lambda: None, vault, lambda: None)
    monkeypatch.setattr(controls, "_active", lambda: (page, scope))
    monkeypatch.setattr(controls, "_warning", warnings.append)
    controls.fill(interactive=True)
    controls.fill(interactive=True)
    assert "ne contient pas" in warnings[0]
    assert "autre adresse" in warnings[1]
    assert len(scripts) == 2  # Only the form probe; no injection on either attempt.
    assert all("synthetic-secret" not in script for script in scripts)


@pytest.mark.skipif(sys.platform != "win32", reason="Gestionnaire d’identification Windows requis")
def test_real_windows_vault_roundtrip_uses_an_isolated_synthetic_entry(monkeypatch):
    monkeypatch.setattr(credential_store, "_TARGET", f"Document Reviewer / test / {uuid4()}")
    written = SourceLogin(
        LoginScope("https://login.example.invalid", "/wiki/login.action"),
        "identifiant-synthétique",
        "phrase-synthétique-🔑",
    )
    try:
        assert WindowsConfluenceCredentialStore().load() is None
        WindowsConfluenceCredentialStore().save(written)
        assert WindowsConfluenceCredentialStore().load() == written
    finally:
        WindowsConfluenceCredentialStore().forget()
    assert WindowsConfluenceCredentialStore().load() is None


@pytest.mark.parametrize(
    ("action", "extra", "buttons", "expected"),
    [
        ("/wiki/dologin.action", "", '<input type="submit" name="login">', "submitted"),
        ("/wiki/login.action", "", '<button name="login">Log in</button>', "submitted"),
        ("/other/dologin.action", "", '<button name="login">Log in</button>', True),
        ("https://other.example.invalid/wiki/dologin.action", "", "<button>Log in</button>", False),
        ("/wiki/dologin.action", '<input name="otp">', "<button>Log in</button>", True),
        (
            "/wiki/dologin.action",
            '<div class="g-recaptcha"></div>',
            "<button>Log in</button>",
            True,
        ),
        ("/wiki/dologin.action", "", "<button>Log in</button><button>Other</button>", True),
        ("/wiki/dologin.action", "", "<button disabled>Log in</button>", True),
        (
            "/wiki/dologin.action",
            "",
            '<button formaction="/other/login.action">Log in</button>',
            False,
        ),
    ],
)
def test_auto_submit_uses_the_unique_native_post_in_qt(
    qtbot, qapp, action, extra, buttons, expected
):
    scope = LoginScope("https://login.example.invalid", "/wiki/login.action")
    login = SourceLogin(scope, "synthetic-user", "synthetic-password", auto_submit=True)
    page = QWebEnginePage(qapp)
    html = (
        f'<form method="post" action="{action}" '
        """onsubmit="document.body.dataset.submitter = event.submitter.name; return false">"""
        '<input type="text" name="os_username" required>'
        '<input type="password" name="os_password" required>'
        f"{extra}{buttons}</form>"
    )
    try:
        with qtbot.waitSignal(page.loadFinished, timeout=5000) as loaded:
            page.setHtml(html, QUrl(scope.origin + scope.path))
        assert loaded.args == [True]
        world = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
        script = login_script(scope, login, submit=True)
        assert _evaluate(qtbot, page, script, world) == expected
        assert _evaluate(qtbot, page, "document.body.dataset.submitter || 'not-submitted'") == (
            "login" if expected == "submitted" else "not-submitted"
        )
        assert _evaluate(qtbot, page, script, world) is False
    finally:
        with qtbot.waitSignal(page.destroyed, timeout=5000):
            page.deleteLater()


def test_refused_login_is_not_resubmitted_on_the_next_load(qtbot, monkeypatch):
    owner = QWidget()
    qtbot.addWidget(owner)
    scope = LoginScope("https://login.example.invalid", "/wiki/login.action")
    login = SourceLogin(scope, "synthetic-user", "synthetic-password", auto_submit=True)
    submissions = []

    def run(script, world, callback):
        is_submit = "requestSubmit" in script
        if login.password in script:
            submissions.append(is_submit)
        callback("submitted" if is_submit else True)

    page = SimpleNamespace(runJavaScript=run)
    controls = SourceLoginControls(
        owner, lambda: None, SimpleNamespace(load=lambda: login), lambda: None
    )
    monkeypatch.setattr(controls, "_active", lambda: (page, scope))
    controls.fill()
    controls.fill()  # Login page returned by the server, e.g. after a failed password.
    assert submissions == [True, False]
    controls.reference_restored()
    controls.fill()
    assert submissions == [True, False, True]
    controls.fill(interactive=True)
    assert submissions == [True, False, True, False]


def test_auto_submit_requires_distinct_opt_in():
    scope = LoginScope("https://login.example.invalid", "/wiki/login.action")
    login = SourceLogin(scope, "synthetic-user", "synthetic-password")
    with pytest.raises(ValueError):
        login_script(scope, login, submit=True)


def test_auto_submit_can_be_enabled_and_disabled_without_reentering_credentials(qtbot, monkeypatch):
    owner = QWidget()
    qtbot.addWidget(owner)
    scope = LoginScope("https://login.example.invalid", "/wiki/login.action")
    original = SourceLogin(scope, "synthetic-user", "synthetic-password")
    saved = [original]
    controls = SourceLoginControls(
        owner,
        lambda: None,
        SimpleNamespace(load=lambda: saved[-1], save=saved.append),
        lambda: None,
    )
    decisions = iter(
        [
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Yes,
        ]
    )
    monkeypatch.setattr(QMessageBox, "question", lambda *args: next(decisions))
    notices = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: notices.append(args[-1]))
    controls.configure_auto_submit()
    assert saved == [original]
    controls.configure_auto_submit()
    assert saved[-1] == SourceLogin(scope, original.username, original.password, auto_submit=True)
    controls.configure_auto_submit()
    assert saved[-1] == original
    assert len(notices) == 2
