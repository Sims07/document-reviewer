import sqlite3
import sys
from contextlib import closing
from io import BytesIO
from pathlib import Path
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .local_file import read_limited
from .navigation import stable_reference
from .ports import DocumentError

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
    """Persistence owned by review_workspace; it stores only confirmed stable URLs."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS workspace_schema (version INTEGER NOT NULL)")
            row = db.execute("SELECT version FROM workspace_schema LIMIT 1").fetchone()
            if row is None:
                db.execute("INSERT INTO workspace_schema VALUES (0)")
                row = (0,)
            if row[0] > 1:
                raise RuntimeError("La base de relecture provient d’une version plus récente.")
            if row[0] < 1:
                db.executescript("""BEGIN IMMEDIATE;
                    CREATE TABLE review_references (
                      item_id TEXT NOT NULL,
                      kind TEXT NOT NULL CHECK(kind IN ('megaopex','confluence')),
                      url TEXT NOT NULL, label TEXT NOT NULL, updated_at TEXT NOT NULL,
                      PRIMARY KEY(item_id, kind));
                    UPDATE workspace_schema SET version=1;
                    """)

    def save_reference(self, kind: str, item_id: UUID, url: str, label: str) -> None:
        if kind not in {"megaopex", "confluence"}:
            raise ValueError("Type de référence inconnu.")
        safe_url = stable_reference(url)
        from urllib.parse import urlsplit

        parsed = urlsplit(safe_url)
        safe_label = f"{parsed.hostname}{parsed.path}"[:200]
        from datetime import UTC, datetime

        with closing(sqlite3.connect(self.path)) as db, db:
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
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "DELETE FROM review_references WHERE item_id=? AND kind=?", (str(item_id), kind)
            )

    def references(self, item_id: UUID) -> tuple[str | None, str | None]:
        with closing(sqlite3.connect(self.path)) as db, db:
            rows = dict(
                db.execute(
                    "SELECT kind,url FROM review_references WHERE item_id=?", (str(item_id),)
                ).fetchall()
            )
        return rows.get("megaopex"), rows.get("confluence")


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


def validate_word_input(content: bytes) -> None:
    """Restrict the experimental Word export to passive DOCX packages."""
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
                if any(
                    element.get("TargetMode", "").lower() == "external"
                    or element.tag.rsplit("}", 1)[-1] in {"instrText", "fldSimple"}
                    for element in xml.iter()
                ):
                    raise DocumentError("Le document contient des champs ou liens externes.")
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
