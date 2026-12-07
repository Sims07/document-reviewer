"""Conservatively project the latest recorded revision from a saved DAL."""

import re
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from pathlib import Path
from xml.etree.ElementTree import Element, ParseError
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MAX_PACKAGE = 64 * 1024 * 1024
_MAX_DOCUMENT = 16 * 1024 * 1024
_MAX_ENTRIES = 10_000
_MAX_ROWS = 1_000
_MAX_OBJECT = 40_000
_HEADINGS = {"historique", "historique des versions", "historique des modifications"}
_COLUMNS = ("version", "date", "objet")
_MARKERS = {_NS + tag for tag in ("bookmarkStart", "bookmarkEnd", "proofErr")}
_TABLE_STRUCTURE = _MARKERS | {_NS + tag for tag in ("tblPr", "tblGrid", "tr")}
_ROW_STRUCTURE = _MARKERS | {_NS + tag for tag in ("trPr", "tblPrEx", "tc")}
_CELL_STRUCTURE = _MARKERS | {_NS + tag for tag in ("tcPr", "p")}
_FRENCH_MONTHS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
_VERSION = re.compile(r"(?:v\s*)?([0-9]{1,6}(?:[.,][0-9]{1,6}){0,7})", re.IGNORECASE)
_TEXT_CONTAINERS = {
    _NS + tag
    for tag in (
        "p",
        "r",
        "hyperlink",
        "ins",
        "moveTo",
        "sdt",
        "sdtContent",
        "smartTag",
        "fldSimple",
    )
}


@dataclass(frozen=True)
class HistoryEntry:
    version: str
    date_text: str
    object_text: str


def _paragraph_text(paragraph: Element) -> str:
    pieces: list[str] = []
    stack = [paragraph]
    while stack:
        node = stack.pop()
        if node.tag in _TEXT_CONTAINERS:
            stack.extend(reversed(node))
        elif node.tag == _NS + "t":
            pieces.append(node.text or "")
        elif node.tag in {_NS + "br", _NS + "cr"}:
            pieces.append("\n")
        elif node.tag == _NS + "tab":
            pieces.append("\t")
        elif node.tag == _NS + "noBreakHyphen":
            pieces.append("\u2011")
        elif node.tag == _NS + "softHyphen":
            pieces.append("\u00ad")
    return "".join(pieces)


def _cell_text(cell: Element) -> str:
    return "\n".join(_paragraph_text(p) for p in cell.findall(_NS + "p"))


def _key(text: str) -> str:
    return " ".join(text.casefold().split()).removesuffix(":").rstrip()


def _calendar_date(text: str) -> date | None:
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            return date.fromisoformat(text)
        numeric = re.fullmatch(r"([0-9]{1,2})([/.-])([0-9]{1,2})\2([0-9]{4})", text)
        if numeric:
            day, _, month, year = numeric.groups()
            return date(int(year), int(month), int(day))
        words = re.fullmatch(r"([0-9]{1,2})(?:er)? ([a-zéû]+) ([0-9]{4})", _key(text))
        if words:
            day, month, year = words.groups()
            return date(int(year), _FRENCH_MONTHS.index(month) + 1, int(day))
    except ValueError:
        return None
    return None


def _numeric_version(text: str) -> tuple[int, ...] | None:
    match = _VERSION.fullmatch(text)
    if match is None:
        return None
    components = tuple(int(part) for part in re.split(r"[.,]", match[1]))
    return components + (0,) * (8 - len(components))


def _ordinary_cells(row: Element) -> list[Element]:
    cells = row.findall(_NS + "tc")
    if (
        any(child.tag not in _ROW_STRUCTURE for child in row)
        or row.find(f"{_NS}trPr/{_NS}gridBefore") is not None
        or any(
            any(child.tag not in _CELL_STRUCTURE for child in cell)
            or cell.find(f"{_NS}tcPr/{_NS}vMerge") is not None
            or cell.find(f"{_NS}tcPr/{_NS}hMerge") is not None
            or cell.find(f"{_NS}tcPr/{_NS}gridSpan") is not None
            for cell in cells
        )
    ):
        return []
    return cells


def _latest_in_table(table: Element) -> HistoryEntry | None:
    rows = table.findall(_NS + "tr")
    if not 2 <= len(rows) <= _MAX_ROWS + 1 or any(
        child.tag not in _TABLE_STRUCTURE for child in table
    ):
        return None
    header = [_key(_cell_text(cell)) for cell in _ordinary_cells(rows[0])]
    if any(header.count(label) != 1 for label in _COLUMNS):
        return None
    version_index, date_index, object_index = (header.index(label) for label in _COLUMNS)
    dated: list[tuple[date, HistoryEntry]] = []
    for row in rows[1:]:
        cells = _ordinary_cells(row)
        if len(cells) != len(header):
            return None
        values = [_cell_text(cell) for cell in cells]
        if not any(value.strip() for value in values):
            continue
        version, date_text = values[version_index].strip(), values[date_index].strip()
        object_text = values[object_index]
        if (
            not 1 <= len(date_text) <= 64
            or not 1 <= len(version) <= 64
            or version.splitlines() != [version]
            or len(object_text) > _MAX_OBJECT
            or not object_text.strip()
        ):
            return None
        when = _calendar_date(date_text)
        if when is None:
            return None
        dated.append((when, HistoryEntry(version, date_text, object_text)))
    if not dated:
        return None
    latest_date = max(when for when, _ in dated)
    numeric = [
        (key, when) for when, entry in dated if (key := _numeric_version(entry.version)) is not None
    ]
    if len(numeric) == len(dated):
        highest = max(key for key, _ in numeric)
        if [when for key, when in numeric if key == highest] != [latest_date]:
            return None
    candidates = [entry for when, entry in dated if when == latest_date]
    if len(candidates) == 1:
        return candidates[0]
    by_version: dict[tuple[int, ...], HistoryEntry] = {}
    for entry in candidates:
        key = _numeric_version(entry.version)
        if key is None or key in by_version:
            return None
        by_version[key] = entry
    return by_version[max(by_version)]


def _parse_document(root: Element) -> HistoryEntry | None:
    body = root.find(_NS + "body") if root.tag == _NS + "document" else None
    if body is None:
        return None
    history_heading = False
    tables: list[Element] = []
    for block in body:
        if block.tag == _NS + "p":
            text = _key(_paragraph_text(block))
            if text:
                history_heading = text in _HEADINGS
        else:
            if history_heading and block.tag == _NS + "tbl":
                tables.append(block)
            history_heading = False
    if len(tables) != 1:
        return None
    return _latest_in_table(tables[0])


def read_latest_history(path: Path) -> HistoryEntry | None:
    """Return no preview for unsupported, unreadable or ambiguous saved documents."""
    if path.suffix.casefold() != ".docx":
        return None
    try:
        with path.open("rb") as source:
            data = source.read(_MAX_PACKAGE + 1)
        if len(data) > _MAX_PACKAGE:
            return None
        with ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > _MAX_ENTRIES:
                return None
            parts = [member for member in members if member.filename == "word/document.xml"]
            if len(parts) != 1 or parts[0].file_size > _MAX_DOCUMENT:
                return None
            with archive.open(parts[0]) as document:
                xml = document.read(_MAX_DOCUMENT + 1)
            if len(xml) > _MAX_DOCUMENT:
                return None
        return _parse_document(fromstring(xml, forbid_dtd=True))
    except (
        OSError,
        BadZipFile,
        DefusedXmlException,
        ParseError,
        RuntimeError,
        NotImplementedError,
        CompressionError,
        EOFError,
        ValueError,
    ):
        return None
