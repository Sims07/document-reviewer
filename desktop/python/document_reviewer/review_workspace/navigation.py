from urllib.parse import parse_qsl, unquote, urlsplit, urlunsplit


def origin(value: str) -> tuple[str, int]:
    if any(char.isspace() or ord(char) < 32 or char == "\\" for char in value):
        raise ValueError("URL invalide")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or "%" in parsed.netloc
    ):
        raise ValueError("Une URL HTTPS sans identifiants est requise")
    port = parsed.port
    if port == 0:
        raise ValueError("Port invalide")
    return parsed.hostname, 443 if port is None else port


_SENSITIVE_KEYS = frozenset(
    {
        "access_token",
        "token",
        "id_token",
        "code",
        "state",
        "session",
        "sessionid",
        "authorization",
        "auth",
        "password",
        "passwd",
        "sid",
        "jsessionid",
        "csrf",
        "xsrf",
        "nonce",
        "client_secret",
        "assertion",
        "samlresponse",
        "samlrequest",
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
        "oauth",
        "sso",
        "authorize",
        "callback",
        "redirect",
        "authentication",
        "saml",
        "session",
    }
)


def stable_reference(value: str) -> str:
    """Validate and normalize a confirmed business link without exposing it in errors."""
    origin(value)
    parsed = urlsplit(value)
    decoded_path = unquote(parsed.path)
    if any(part.casefold() in _AUTH_PATHS for part in decoded_path.split("/")):
        raise ValueError(
            "Cette adresse ressemble à une page de connexion ; "
            "aucune association n’a été enregistrée."
        )
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        normalized = key.casefold().replace("-", "_")
        value_text = value.casefold()
        sensitive = (
            "token",
            "secret",
            "session",
            "csrf",
            "xsrf",
            "nonce",
            "password",
            "auth",
            "oauth",
            "sso",
            "login",
            "ticket",
            "relaystate",
        )
        if (
            normalized in _SENSITIVE_KEYS
            or any(term in normalized for term in sensitive)
            or any(term in value_text for term in sensitive)
        ):
            raise ValueError(
                "Cette adresse contient un paramètre sensible ; corrigez-la avant association."
            )
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


def origin_address(site: tuple[str, int]) -> str:
    host, port = site
    authority = f"[{host}]" if ":" in host else host
    return f"https://{authority}" if port == 443 else f"https://{authority}:{port}"
