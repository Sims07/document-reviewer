from pathlib import Path
from typing import Protocol

from .domain import Pagination


class DocumentError(Exception):
    """Document could not be opened or converted."""


class WordConverter(Protocol):
    def convert(self, source: Path, destination: Path) -> None: ...


class DocumentReader(Protocol):
    def show_pdf(self, content: bytes, pagination: Pagination) -> None: ...
    def show_docx(self, content: bytes, text: str) -> None: ...
    def show_text(self, text: str) -> None: ...
    def clear(self) -> None: ...
