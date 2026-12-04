import sys
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript

from document_reviewer.review_workspace.credential_store import WindowsConfluenceCredentialStore
from document_reviewer.review_workspace.login_form import login_scope, login_script
from document_reviewer.review_workspace.ports import CredentialStoreError, LoginScope, SourceLogin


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
        stored[entry["TargetName"]] = entry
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
