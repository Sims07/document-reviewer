import sqlite3
import sys
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID
from xml.etree.ElementTree import Element
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .api import VersionAdr
from .local_file import read_limited
from .navigation import stable_reference
from .ports import DocumentError, ReferenceStorageError

_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MAX_XML = 16 * 1024 * 1024
_DRIVE_FIXED = 3
_INVALID_DOCX = (
    OSError,
    KeyError,
    BadZipFile,
    ValueError,
    SyntaxError,
    RuntimeError,
    DefusedXmlException,
)


class SQLiteReferenceCatalog:
    """Local storage for confirmed references and explicitly approved source origins."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS workspace_schema (version INTEGER NOT NULL)")
            row = db.execute("SELECT version FROM workspace_schema LIMIT 1").fetchone()
            if row is None:
                db.execute("INSERT INTO workspace_schema VALUES (0)")
                row = (0,)
            if row[0] > 4:
                raise RuntimeError("La base de relecture provient d’une version plus récente.")
            if row[0] < 1:
                db.execute("""CREATE TABLE review_references (
                      item_id TEXT NOT NULL,
                      kind TEXT NOT NULL CHECK(kind IN ('megaopex','confluence')),
                      url TEXT NOT NULL, label TEXT NOT NULL, updated_at TEXT NOT NULL,
                      PRIMARY KEY(item_id, kind))""")
            if row[0] < 2:
                db.execute("""CREATE TABLE source_origins (
                    kind TEXT NOT NULL CHECK(kind IN ('megaopex','confluence')),
                    host TEXT NOT NULL, port INTEGER NOT NULL,
                    PRIMARY KEY(kind, host, port))""")
            if row[0] < 3:
                db.execute(
                    "ALTER TABLE source_origins ADD COLUMN is_primary INTEGER NOT NULL "
                    "DEFAULT 0 CHECK(is_primary IN (0, 1))"
                )
                db.execute(
                    "CREATE UNIQUE INDEX source_primary_origin ON source_origins(kind) "
                    "WHERE is_primary = 1"
                )
            if row[0] < 4:
                db.execute("""CREATE TABLE version_adrs (
                    version_id TEXT NOT NULL, adr_id TEXT NOT NULL,
                    label TEXT NOT NULL, url TEXT NOT NULL,
                    PRIMARY KEY(version_id, adr_id), UNIQUE(version_id, url))""")
                db.execute("UPDATE workspace_schema SET version=4")

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self.path, timeout=0.25)) as db, db:
                yield db
        except sqlite3.Error:
            raise ReferenceStorageError(
                "Opération impossible sur les références locales."
            ) from None

    def save_reference(
        self, kind: str, item_id: UUID, url: str, label: str, *, confirmed: bool = False
    ) -> None:
        if kind not in {"megaopex", "confluence"}:
            raise ValueError("Type de référence inconnu.")
        safe_url = stable_reference(url, confirmed=confirmed)
        safe_label = urlsplit(safe_url).hostname
        with self._transaction() as db:
            db.execute(
                """INSERT INTO review_references VALUES(?,?,?,?,?)
                ON CONFLICT(item_id,kind) DO UPDATE SET url=excluded.url,label=excluded.label,
                updated_at=excluded.updated_at""",
                (
                    str(item_id),
                    kind,
                    safe_url,
                    safe_label or label[:200],
                    datetime.now(UTC).isoformat(),
                ),
            )

    def remove_reference(self, kind: str, item_id: UUID) -> None:
        with self._transaction() as db:
            db.execute(
                "DELETE FROM review_references WHERE item_id=? AND kind=?", (str(item_id), kind)
            )

    def references(self, item_id: UUID) -> tuple[str | None, str | None]:
        with self._transaction() as db:
            rows = dict(
                db.execute(
                    "SELECT kind,url FROM review_references WHERE item_id=?", (str(item_id),)
                ).fetchall()
            )
        return rows.get("megaopex"), rows.get("confluence")

    def version_adrs(self, version_id: UUID) -> tuple[VersionAdr, ...]:
        with self._transaction() as db:
            rows = db.execute(
                "SELECT adr_id,label,url FROM version_adrs WHERE version_id=? ORDER BY rowid",
                (str(version_id),),
            ).fetchall()
            return tuple(VersionAdr(UUID(adr_id), label, url) for adr_id, label, url in rows)

    def save_version_adr(self, version_id: UUID, adr: VersionAdr) -> None:
        label = " ".join(adr.label.split())
        if not label or len(label) > 100:
            raise ValueError("Saisissez un intitulé de 1 à 100 caractères.")
        url = stable_reference(adr.url)
        if len(url) > 4096:
            raise ValueError("L’adresse est trop longue.")
        with self._transaction() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT adr_id,url FROM version_adrs WHERE version_id=?", (str(version_id),)
            ).fetchall()
            key = str(adr.adr_id)
            if any(other_id != key and other_url == url for other_id, other_url in existing):
                raise ValueError("Cette page est déjà associée à la version.")
            if len(existing) >= 24 and not any(other_id == key for other_id, _ in existing):
                raise ValueError("La version accepte au maximum 24 ADR.")
            db.execute(
                """INSERT INTO version_adrs VALUES(?,?,?,?)
                ON CONFLICT(version_id,adr_id) DO UPDATE SET
                    label=excluded.label,url=excluded.url""",
                (str(version_id), key, label, url),
            )

    def remove_version_adr(self, version_id: UUID, adr_id: UUID) -> None:
        with self._transaction() as db:
            db.execute(
                "DELETE FROM version_adrs WHERE version_id=? AND adr_id=?",
                (str(version_id), str(adr_id)),
            )

    def source_access(self, kind: str) -> tuple[tuple[str, int] | None, set[tuple[str, int]]]:
        with self._transaction() as db:
            rows = db.execute(
                "SELECT host, port, is_primary FROM source_origins WHERE kind=?", (kind,)
            )
            primary: tuple[str, int] | None = None
            extras: set[tuple[str, int]] = set()
            for host, port, is_primary in rows:
                if is_primary:
                    primary = host, port
                else:
                    extras.add((host, port))
            return primary, extras

    def source_origins(self, kind: str) -> set[tuple[str, int]]:
        primary, extras = self.source_access(kind)
        return extras | ({primary} if primary is not None else set())

    def save_source_origins(
        self, kind: str, origins: set[tuple[str, int]], primary: tuple[str, int] | None = None
    ) -> None:
        sites = origins | ({primary} if primary is not None else set())
        with self._transaction() as db:
            db.execute("DELETE FROM source_origins WHERE kind=?", (kind,))
            db.executemany(
                "INSERT INTO source_origins (kind, host, port, is_primary) VALUES(?,?,?,?)",
                ((kind, host, port, (host, port) == primary) for host, port in sites),
            )


def read_docx_text(source: Path) -> str:
    """Read body paragraphs without resolving any external resource."""
    return _docx_text(read_limited(source))


def _docx_text(content: bytes) -> str:
    try:
        with (
            ZipFile(BytesIO(content)) as archive,
            archive.open("word/document.xml") as body,
        ):
            data = body.read(_MAX_XML + 1)
        if len(data) > _MAX_XML:
            raise DocumentError("Le contenu du document dépasse la limite de lecture.")
        root = fromstring(data, forbid_dtd=True)
    except _INVALID_DOCX as error:
        raise DocumentError("DOCX illisible.") from error
    return "\n".join(
        "".join(part.text or "" for part in paragraph.iter(f"{_WORD_NS}t"))
        for paragraph in root.iter(f"{_WORD_NS}p")
    )


def read_docx_preview(source: Path) -> tuple[bytes, str]:
    """Bound the archive before passing it to the passive HTML renderer."""
    content = read_limited(source)
    if len(content) > 20 * 1024 * 1024:
        raise DocumentError("DOCX supérieur à 20 Mio : utiliser un PDF local.")
    try:
        with ZipFile(BytesIO(content)) as archive:
            members = archive.infolist()
            if (
                len(members) > 10_000
                or len({member.filename for member in members}) != len(members)
                or sum(member.file_size for member in members) > 128 * 1024 * 1024
            ):
                raise DocumentError("Le contenu du document dépasse la limite de lecture.")
            for member in members:
                if member.filename.lower().endswith((".xml", ".rels")):
                    if member.file_size > _MAX_XML:
                        raise DocumentError("Composant DOCX trop volumineux.")
                    fromstring(archive.read(member), forbid_dtd=True)
    except _INVALID_DOCX as error:
        raise DocumentError("DOCX illisible.") from error
    return content, _docx_text(content)


_NATIVE_WORD_FIELDS = {
    "DOCPROPERTY",
    "NOTEREF",
    "NUMPAGES",
    "PAGE",
    "PAGEREF",
    "REF",
    "SECTION",
    "SECTIONPAGES",
    "SEQ",
    "STYLEREF",
    "TOC",
}


def _word_field_instructions(xml: Element) -> Iterator[str]:
    fields: list[list[str] | None] = []
    for element in xml.iter():
        if element.tag == f"{_WORD_NS}fldSimple":
            yield element.get(f"{_WORD_NS}instr", "")
        elif element.tag == f"{_WORD_NS}fldChar":
            kind = element.get(f"{_WORD_NS}fldCharType")
            if kind == "begin":
                fields.append([])
            elif kind in {"separate", "end"} and fields:
                parts = fields.pop()
                if parts is not None:
                    yield "".join(parts)
                if kind == "separate":
                    fields.append(None)
        elif element.tag == f"{_WORD_NS}instrText":
            if fields and fields[-1] is not None:
                fields[-1].append(element.text or "")
            else:
                yield element.text or ""
    for parts in fields:
        if parts is not None:
            yield "".join(parts)


def validate_word_input(content: bytes, *, native: bool = False) -> None:
    """Validate the package before opening it in Word."""
    try:
        with ZipFile(BytesIO(content)) as archive:
            names = archive.namelist()
            if "word/document.xml" not in names or "[Content_Types].xml" not in names:
                raise DocumentError("Le fichier ne contient pas un document Word valide.")
            members = archive.infolist()
            if sum(member.file_size for member in members) > 128 * 1024 * 1024:
                raise DocumentError("Le document décompressé dépasse la limite de lecture.")
            for member in members:
                name = member.filename.lower()
                if any(part in name for part in ("/embeddings/", "/activex/", "vbaproject")):
                    raise DocumentError("Le document contient des objets actifs ou incorporés.")
                if not name.endswith((".rels", ".xml")):
                    continue
                if member.file_size > _MAX_XML:
                    raise DocumentError("Composant DOCX trop volumineux.")
                xml = fromstring(archive.read(member), forbid_dtd=True)
                for element in xml.iter():
                    if element.get("TargetMode", "").lower() == "external":
                        hyperlink = element.get("Type", "").endswith("/hyperlink")
                        if not native or not hyperlink:
                            raise DocumentError("Le document contient des liens externes.")
                for instruction in _word_field_instructions(xml):
                    tokens = instruction.split(maxsplit=1)
                    if not native or (tokens and tokens[0].upper() not in _NATIVE_WORD_FIELDS):
                        raise DocumentError(
                            "Le document contient des champs Word non pris en charge."
                        )
    except _INVALID_DOCX as error:
        raise DocumentError("DOCX illisible.") from error


class WordComConverter:
    def convert(self, source: Path, destination: Path) -> None:
        if sys.platform != "win32":
            raise DocumentError("Word Desktop est requis sous Windows.")
        try:
            import pythoncom
            import win32con
            import win32file
            from win32com.client import DispatchEx

            if win32file.GetDriveType(str(destination.anchor)) != _DRIVE_FIXED:
                raise DocumentError("Le dossier temporaire doit être sur un disque local.")
            # Keep the original file and its security metadata. Deny writes and
            # replacement between validation and the read-only COM operation.
            lock = win32file.CreateFile(
                str(source),
                win32con.GENERIC_READ,
                win32con.FILE_SHARE_READ,
                None,
                win32con.OPEN_EXISTING,
                win32con.FILE_ATTRIBUTE_NORMAL,
                None,
            )
            try:
                validate_word_input(read_limited(source))
                pythoncom.CoInitialize()
                try:
                    word = DispatchEx("Word.Application")
                    try:
                        previous_security = word.AutomationSecurity
                        previous_links = word.Options.UpdateLinksAtOpen
                        try:
                            word.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
                            word.Options.UpdateLinksAtOpen = False
                            document = word.Documents.Open(
                                str(source), ReadOnly=True, AddToRecentFiles=False
                            )
                            try:
                                document.ExportAsFixedFormat(str(destination), 17)
                            finally:
                                document.Close(SaveChanges=0)
                        finally:
                            word.Options.UpdateLinksAtOpen = previous_links
                            word.AutomationSecurity = previous_security
                    finally:
                        word.Quit(SaveChanges=0)
                finally:
                    pythoncom.CoUninitialize()
            finally:
                lock.Close()
        except DocumentError:
            raise
        except Exception as error:
            raise DocumentError("Export Word indisponible sur ce poste.") from error
