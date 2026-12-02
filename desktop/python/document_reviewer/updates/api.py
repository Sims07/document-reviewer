"""Public contracts for the technical updater."""

from dataclasses import dataclass

UPDATE_EXIT = 42


@dataclass(frozen=True)
class Release:
    build: int
    version: str
    url: str
    digest: str
    size: int
