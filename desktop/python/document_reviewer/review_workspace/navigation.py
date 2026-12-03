from urllib.parse import parse_qsl, unquote, urlsplit

_URL_ERROR = "Ouvrez une page métier à une adresse HTTPS sans identifiants."


def origin(value: str) -> tuple[str, int]:
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 or char == "\\" for char in value):
        raise ValueError(_URL_ERROR)
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise ValueError(_URL_ERROR) from None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or "%" in parsed.netloc
        or port == 0
    ):
        raise ValueError(_URL_ERROR)
    return parsed.hostname, 443 if port is None else port


_AUTH_KEYS = frozenset(
    {
        "access_token",
        "accesstoken",
        "token",
        "id_token",
        "idtoken",
        "refresh_token",
        "refreshtoken",
        "authorization",
        "api_key",
        "apikey",
        "x_amz_signature",
        "x_goog_signature",
        "password",
        "passwd",
        "sessionid",
        "session_id",
        "jsessionid",
        "client_secret",
        "samlresponse",
        "saml_response",
        "samlrequest",
        "saml_request",
        "assertion",
        "authorization_code",
        "auth_code",
        "oauth_token",
        "oauth_verifier",
        "code_verifier",
        "code_challenge",
    }
)
_AMBIGUOUS_KEYS = frozenset(
    {
        "code",
        "state",
        "session",
        "auth",
        "sid",
        "csrf",
        "xsrf",
        "nonce",
        "relaystate",
        "signature",
        "sig",
        "ticket",
        "key",
    }
)
_AUTH_PATHS = frozenset(
    {
        "login",
        "logout",
        "signin",
        "signout",
        "sign-in",
        "sign-out",
        "oauth",
        "oauth2",
        "sso",
        "authorize",
        "callback",
        "redirect",
        "authentication",
        "saml",
        "saml2",
        "login.action",
        "logout.action",
        "j_security_check",
    }
)
_AUTH_ERROR = (
    "Cette adresse sert à l’authentification. Terminez la connexion, "
    "puis ouvrez la page métier à associer."
)


def _auth_path(path: str) -> bool:
    return any(
        part.partition(";")[0].casefold() in _AUTH_PATHS for part in unquote(path).split("/")
    )


def _reference_requires_confirmation(value: str) -> bool:
    origin(value)
    parsed = urlsplit(value)
    fragment_path, _, fragment_query = parsed.fragment.partition("?")
    if _auth_path(parsed.path) or _auth_path(fragment_path.removeprefix("!")):
        raise ValueError(_AUTH_ERROR)
    # Inspect query, hash-router query and matrix parameters without rewriting the URL.
    matrix = [
        segment.partition(";")[2].replace(";", "&")
        for path in (parsed.path, fragment_path)
        for segment in path.split("/")
        if ";" in segment
    ]
    params = [
        (key.casefold().replace("-", "_"), parameter)
        for group in (parsed.query, fragment_query or fragment_path, *matrix)
        for key, parameter in parse_qsl(group, keep_blank_values=True)
    ]
    keys = {key for key, _ in params}
    if keys & _AUTH_KEYS or ({"code", "state"} <= keys):
        raise ValueError(_AUTH_ERROR)
    for key, parameter in params:
        parts = parameter.split(".")
        if (
            parameter.casefold().startswith("bearer ")
            or (len(parts) in (3, 5) and parts[0].startswith("eyJ") and all(parts))
            or (key == "ticket" and parameter.startswith(("ST-", "PT-", "PGT-")))
        ):
            raise ValueError(_AUTH_ERROR)
    return bool(keys & _AMBIGUOUS_KEYS)


def requires_reference_confirmation(value: str, approved_origins: set[tuple[str, int]]) -> bool:
    if origin(value) not in approved_origins:
        raise ValueError("Ouvrez directement la page HTTPS du référentiel avant de l’associer.")
    return _reference_requires_confirmation(value)


def stable_reference(value: str, *, confirmed: bool = False) -> str:
    """Return an exact business URL approved for persistence or restoration."""
    if _reference_requires_confirmation(value) and not confirmed:
        raise ValueError("Confirmez l’enregistrement des paramètres dans le stockage local.")
    return value


def origin_address(site: tuple[str, int]) -> str:
    host, port = site
    authority = f"[{host}]" if ":" in host else host
    return f"https://{authority}" if port == 443 else f"https://{authority}:{port}"
