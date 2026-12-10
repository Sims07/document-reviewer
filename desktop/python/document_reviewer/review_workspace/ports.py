from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from uuid import UUID

from .api import DocumentLocation, DocumentRevisionId, VersionAdr
from .domain import Pagination


class DocumentError(Exception):
    """Document could not be opened or converted."""


class WordConverter(Protocol):
    def convert(self, source: Path, destination: Path) -> None: ...


class DocumentReader(Protocol):
    @property
    def revision_id(self) -> DocumentRevisionId | None: ...

    def show_pdf(
        self, content: bytes, pagination: Pagination, revision_id: DocumentRevisionId | None = None
    ) -> None: ...
    def show_docx(
        self, content: bytes, text: str, revision_id: DocumentRevisionId | None = None
    ) -> None: ...
    def show_text(self, text: str, revision_id: DocumentRevisionId | None = None) -> None: ...
    def clear(self) -> None: ...
    def selected_text_and_location(
        self,
    ) -> tuple[str, DocumentLocation | None, int | None, int | None] | None: ...
    def navigate_to(
        self, location: DocumentLocation | None, logical_position: int | None
    ) -> bool: ...


class ReferenceStorageError(Exception):
    """The local reference store could not complete its operation."""


class ReferenceCatalog(Protocol):
    def save_reference(
        self, kind: str, item_id: UUID, url: str, label: str, *, confirmed: bool = False
    ) -> None: ...
    def remove_reference(self, kind: str, item_id: UUID) -> None: ...
    def references(self, item_id: UUID) -> tuple[str | None, str | None]: ...


class VersionAdrCatalog(Protocol):
    def version_adrs(self, version_id: UUID) -> tuple[VersionAdr, ...]: ...
    def save_version_adr(self, version_id: UUID, adr: VersionAdr) -> None: ...
    def remove_version_adr(self, version_id: UUID, adr_id: UUID) -> None: ...


@dataclass(frozen=True)
class LoginScope:
    origin: str
    path: str


@dataclass(frozen=True)
class SourceLogin:
    scope: LoginScope
    username: str = field(repr=False)
    password: str = field(repr=False)
    auto_submit: bool = False


class CredentialStoreError(Exception):
    """The operating-system credential store could not complete its operation."""


class SourceCredentialStore(Protocol):
    def load(self) -> SourceLogin | None: ...
    def save(self, login: SourceLogin) -> None: ...
    def forget(self) -> None: ...
