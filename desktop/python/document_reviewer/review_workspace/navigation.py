from urllib.parse import urlsplit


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
