from pathlib import Path
from typing import Protocol
from uuid import UUID

from .api import DocumentLocation, DocumentRevisionId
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
