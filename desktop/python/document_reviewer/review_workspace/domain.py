"""Document positions belong to a specific immutable revision."""

from dataclasses import dataclass
from enum import StrEnum
from typing import NewType
from uuid import UUID

DocumentRevisionId = NewType("DocumentRevisionId", UUID)


class Pagination(StrEnum):
    WORD_EXPORT = "word-export"
    SOURCE_PDF = "source-pdf"


@dataclass(frozen=True)
class DocumentLocation:
    revision_id: DocumentRevisionId
    pagination: Pagination
    page: int
    start: int | None = None
    length: int | None = None

    def __post_init__(self) -> None:
        if self.page < 1:
            raise ValueError("Page numbers start at one")
        if (self.start is None) != (self.length is None):
            raise ValueError("Both selection offsets are required")
        if self.start is not None and (self.start < 0 or self.length is None or self.length < 1):
            raise ValueError("Invalid text range")
