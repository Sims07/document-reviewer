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
    if (form.method !== 'post' || !permitted(form) ||
        new URL(form.action, location.href).origin !== scope.origin ||
        (form.target && form.target !== '_self')) continue;
    const elements = Array.from(form.elements);
    if (elements.some((element) => element.hasAttribute('formaction') ||
        element.hasAttribute('formtarget') || element.hasAttribute('formmethod'))) continue;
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
    if (users.length === 1) matching.push([users[0], password]);
}
if (matching.length !== 1) return false;
const [[user, password]] = matching;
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


def login_script(scope: LoginScope, login: SourceLogin | None = None) -> str:
    location = json.dumps({"origin": scope.origin, "path": scope.path})
    finish = "return !password.value;"
    if login is not None:
        if login.scope != scope:
            raise ValueError("Adresse de connexion différente.")
        secret = json.dumps([login.username, login.password])
        finish = f"""
const [username, secret] = {secret};
if (password.value || (user.value && user.value !== username)) return false;
user.value = username;
password.value = secret;
return true;
"""
    # No event handlers, network calls, form submission, or returned field values.
    return f"(() => {{ const scope = {location}; {_FORM} {finish} }})()"
