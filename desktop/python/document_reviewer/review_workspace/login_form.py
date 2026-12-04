"""Login-form recognition in the top-level, isolated Qt WebEngine script world."""

import json
from urllib.parse import urlsplit

from .navigation import origin, origin_address
from .ports import LoginScope, SourceLogin

_FORM = r"""
if (!window.isSecureContext || window !== window.top ||
    location.origin !== scope.origin || location.pathname !== scope.path) return false;
const visible = (field) => !field.matches(':disabled') && !field.readOnly &&
    field.getClientRects().length > 0 && getComputedStyle(field).visibility === 'visible';
const permitted = (field) => field.autocomplete.trim().toLowerCase() !== 'off';
const matching = [];
for (const form of document.forms) {
    const action = new URL(form.action, location.href);
    if (form.method !== 'post' || !permitted(form) || action.origin !== scope.origin ||
        action.username || action.password ||
        (scope.actions && !scope.actions.includes(action.pathname)) ||
        (form.target && form.target !== '_self')) continue;
    const elements = Array.from(form.elements);
    if (elements.some((element) => element.hasAttribute('formaction') ||
        element.hasAttribute('formtarget') || element.hasAttribute('formmethod') ||
        (scope.submit && element.hasAttribute('formenctype')))) continue;
    const inputs = elements.filter((element) => element instanceof HTMLInputElement);
    const passwords = inputs.filter((input) => input.type === 'password');
    if (passwords.length !== 1) continue;
    const [password] = passwords;
    const purpose = password.autocomplete.toLowerCase().split(/\s+/);
    if (!visible(password) || !permitted(password) || purpose.includes('new-password') ||
        purpose.includes('one-time-code') ||
        !(purpose.includes('current-password') ||
          /^(os_password|password|passwd|pass|j_password)$/i.test(password.name))) continue;
    const users = inputs.filter((input) => ['text', 'email'].includes(input.type) &&
        visible(input) && permitted(input) &&
        (input.autocomplete.toLowerCase().split(/\s+/).includes('username') ||
         /^(os_username|username|user|email|login|j_username)$/i.test(input.name)));
    if (users.length !== 1) continue;
    if (scope.actions && (users[0].name.toLowerCase() !== 'os_username' ||
        password.name.toLowerCase() !== 'os_password')) continue;
    matching.push([users[0], password, form, elements]);
}
if (matching.length !== 1) return false;
const [[user, password, form, elements]] = matching;
"""


def login_scope(address: str) -> LoginScope | None:
    try:
        site = origin(address)
        path = urlsplit(address).path or "/"
    except ValueError:
        return None
    # Never retain session IDs that old servers can embed as path parameters.
    if ";" in path or "%3b" in path.lower() or len(path) > 1024:
        return None
    return LoginScope(origin_address(site), path)


_ATLASSIAN_LOGIN_ACTIONS = ("login.action", "dologin.action")


def can_reuse_login(saved: LoginScope, current: LoginScope) -> bool:
    if saved.origin != current.origin:
        return False
    if saved.path == current.path:
        return True
    saved_context, _, saved_action = saved.path.rpartition("/")
    current_context, _, current_action = current.path.rpartition("/")
    return (
        saved_context == current_context
        and saved_action in _ATLASSIAN_LOGIN_ACTIONS
        and current_action in _ATLASSIAN_LOGIN_ACTIONS
    )


def supports_auto_submit(scope: LoginScope) -> bool:
    return scope.path.rpartition("/")[2] in _ATLASSIAN_LOGIN_ACTIONS


def login_script(
    scope: LoginScope, login: SourceLogin | None = None, *, submit: bool = False
) -> str:
    if submit and (login is None or not login.auto_submit or not supports_auto_submit(scope)):
        raise ValueError("Validation automatique non autorisée.")
    actions = None
    finish = "return !password.value;"
    if login is not None:
        if not can_reuse_login(login.scope, scope):
            raise ValueError("Adresse de connexion différente.")
        if login.scope.path != scope.path:
            context = scope.path.rpartition("/")[0]
            actions = [f"{context}/{name}" for name in _ATLASSIAN_LOGIN_ACTIONS]
        secret = json.dumps([login.username, login.password])
        finish = f"""
const [username, secret] = {secret};
if (password.value || (user.value && user.value !== username)) return false;
user.value = username;
password.value = secret;
"""
        if not submit:
            finish += "return true;"
    if submit:
        context = scope.path.rpartition("/")[0]
        native_actions = json.dumps([f"{context}/{name}" for name in _ATLASSIAN_LOGIN_ACTIONS])
        finish += f"""
const nativeActions = {native_actions};
const action = new URL(form.action, location.href);
const challenges = '[autocomplete~="one-time-code" i], [name*="captcha" i], ' +
    '[name*="otp" i], .g-recaptcha, .h-captcha, .cf-turnstile';
const submitters = elements.filter((element) =>
    (element instanceof HTMLButtonElement || element instanceof HTMLInputElement) &&
    element.type === 'submit' && visible(element));
if (!nativeActions.includes(action.pathname) ||
    user.name.toLowerCase() !== 'os_username' || password.name.toLowerCase() !== 'os_password' ||
    form.enctype !== 'application/x-www-form-urlencoded' || form.noValidate ||
    form.querySelector(challenges) || elements.some((element) => element.matches(challenges)) ||
    submitters.length !== 1 || submitters[0].formNoValidate ||
    !HTMLFormElement.prototype.checkValidity.call(form)) return true;
HTMLFormElement.prototype.requestSubmit.call(form, submitters[0]);
return 'submitted';
"""
    location = json.dumps(
        {"origin": scope.origin, "path": scope.path, "actions": actions, "submit": submit}
    )
    # The isolated script returns only a status, never the field values.
    return f"(() => {{ const scope = {location}; {_FORM} {finish} }})()"
