from pathlib import Path

from .ports import DocumentError

MAX_DOCUMENT_BYTES = 64 * 1024 * 1024


def read_limited(source: Path) -> bytes:
    try:
        with source.open("rb") as stream:
            content = stream.read(MAX_DOCUMENT_BYTES + 1)
    except OSError as error:
        raise DocumentError("Le fichier ne peut pas être lu.") from error
    if len(content) > MAX_DOCUMENT_BYTES:
        raise DocumentError("Le fichier dépasse la limite de lecture.")
    return content
