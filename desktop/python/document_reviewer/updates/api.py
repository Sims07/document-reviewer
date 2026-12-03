"""Public contracts for the technical updater."""

from dataclasses import dataclass

UPDATE_EXIT = 42


class UpdateCheckError(RuntimeError):
    """A fixed diagnostic safe to display without exposing network details."""


@dataclass(frozen=True)
class Release:
    build: int
    version: str
    url: str
    digest: str
    size: int
    notes: str = ""
