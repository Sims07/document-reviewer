"""SQLite persistence for the campaign bounded context."""

import hashlib
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import UUID

from .api import CampaignId, DalId, ProductId, ProductVersionId, ReviewItemId, ReviewStatus
from .domain import (
    DocumentRevision,
    Product,
    ProductVersion,
    ReviewCampaign,
    ReviewItem,
)


class SQLiteCampaignStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._migrate()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _migrate(self) -> None:
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS campaign_schema (version INTEGER NOT NULL)")
            row = db.execute("SELECT version FROM campaign_schema LIMIT 1").fetchone()
            if row is None:
                db.execute("INSERT INTO campaign_schema VALUES (0)")
                version = 0
            else:
                version = int(row[0])
            if version > 2:
                raise RuntimeError("La base de campagnes provient d’une version plus récente.")
            if version < 1:
                db.executescript(
                    """BEGIN IMMEDIATE;
                    CREATE TABLE products (
                      id TEXT PRIMARY KEY, name TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE product_versions (
                      id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id),
                      name TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0,
                      UNIQUE(product_id, name)
                    );
                    CREATE TABLE campaigns (
                      id TEXT PRIMARY KEY, version_id TEXT NOT NULL REFERENCES product_versions(id),
                      name TEXT NOT NULL, created_at TEXT NOT NULL,
                      archived INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE review_items (
                      id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                      dal_id TEXT NOT NULL, name TEXT NOT NULL, document_version TEXT NOT NULL,
                      source_path TEXT NOT NULL, revision_id TEXT NOT NULL,
                      fingerprint TEXT NOT NULL, size INTEGER NOT NULL,
                      modified_ns INTEGER NOT NULL,
                      status TEXT NOT NULL CHECK(status IN ('TODO','IN_PROGRESS','DONE')),
                      last_modified TEXT NOT NULL,
                      UNIQUE(campaign_id, source_path)
                    );
                    CREATE TABLE document_revisions (
                      id TEXT NOT NULL, item_id TEXT NOT NULL REFERENCES review_items(id),
                      fingerprint TEXT NOT NULL, size INTEGER NOT NULL,
                      modified_ns INTEGER NOT NULL,
                      discovered_at TEXT NOT NULL, PRIMARY KEY(item_id, fingerprint)
                    );
                    CREATE INDEX review_items_campaign_status
                      ON review_items(campaign_id, status);
                    UPDATE campaign_schema SET version = 1;
                    COMMIT;
                    """
                )
                version = 1
            if version < 2:
                db.executescript(
                    """BEGIN IMMEDIATE;
                    CREATE TABLE campaign_selection (
                      singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                      campaign_id TEXT NOT NULL, item_id TEXT, updated_at TEXT NOT NULL
                    );
                    UPDATE campaign_schema SET version=2;
                    COMMIT;
                    """
                )

    def save_product(self, product: Product) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                """INSERT INTO products(id,name,archived) VALUES(?,?,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, archived=excluded.archived""",
                (str(product.product_id), product.name, int(product.archived)),
            )

    def save_version(self, version: ProductVersion) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                """INSERT INTO product_versions(id,product_id,name,archived) VALUES(?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, archived=excluded.archived""",
                (
                    str(version.version_id),
                    str(version.product_id),
                    version.name,
                    int(version.archived),
                ),
            )

    def save_campaign(self, campaign: ReviewCampaign) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                """INSERT INTO campaigns(id,version_id,name,created_at,archived)
                VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,
                archived=excluded.archived""",
                (
                    str(campaign.campaign_id),
                    str(campaign.version_id),
                    campaign.name,
                    campaign.created_at.isoformat(),
                    int(campaign.archived),
                ),
            )

    def save_item(self, item: ReviewItem) -> None:
        with closing(self._connect()) as db, db:
            self._save_item(db, item)

    def save_items(self, items: Sequence[ReviewItem]) -> None:
        with closing(self._connect()) as db, db:
            for item in items:
                self._save_item(db, item)

    @staticmethod
    def _save_item(db: sqlite3.Connection, item: ReviewItem) -> None:
        db.execute(
            """INSERT INTO review_items(id,campaign_id,dal_id,name,document_version,
                source_path,revision_id,fingerprint,size,modified_ns,status,last_modified)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                name=excluded.name, document_version=excluded.document_version,
                source_path=excluded.source_path, revision_id=excluded.revision_id,
                fingerprint=excluded.fingerprint,size=excluded.size,modified_ns=excluded.modified_ns,
                status=excluded.status,last_modified=excluded.last_modified""",
            (
                str(item.item_id),
                str(item.campaign_id),
                str(item.dal_id),
                item.name,
                item.document_version,
                item.source_path,
                str(item.revision.revision_id),
                item.revision.fingerprint,
                item.revision.size,
                item.revision.modified_ns,
                item.status.value,
                item.last_modified.isoformat(),
            ),
        )
        db.execute(
            """INSERT OR IGNORE INTO document_revisions
                (id,item_id,fingerprint,size,modified_ns,discovered_at) VALUES(?,?,?,?,?,?)""",
            (
                str(item.revision.revision_id),
                str(item.item_id),
                item.revision.fingerprint,
                item.revision.size,
                item.revision.modified_ns,
                datetime.now().astimezone().isoformat(),
            ),
        )

    def version_exists(self, version_id: ProductVersionId) -> bool:
        with closing(self._connect()) as db, db:
            return (
                db.execute(
                    "SELECT 1 FROM product_versions WHERE id=? AND archived=0",
                    (str(version_id),),
                ).fetchone()
                is not None
            )

    def products(self, include_archived: bool = False) -> tuple[Product, ...]:
        query = "SELECT * FROM products" + ("" if include_archived else " WHERE archived=0")
        with closing(self._connect()) as db, db:
            return tuple(
                Product(ProductId(UUID(row["id"])), row["name"], bool(row["archived"]))
                for row in db.execute(query)
            )

    def versions(self, product_id: ProductId) -> tuple[ProductVersion, ...]:
        with closing(self._connect()) as db, db:
            return tuple(
                ProductVersion(
                    ProductVersionId(UUID(row["id"])),
                    ProductId(UUID(row["product_id"])),
                    row["name"],
                    bool(row["archived"]),
                )
                for row in db.execute(
                    "SELECT * FROM product_versions WHERE product_id=?", (str(product_id),)
                )
            )

    def campaigns(self, version_id: ProductVersionId | None = None) -> tuple[ReviewCampaign, ...]:
        query = "SELECT * FROM campaigns" + (" WHERE version_id=?" if version_id else "")
        with closing(self._connect()) as db, db:
            rows = db.execute(query, (str(version_id),) if version_id else ())
            return tuple(
                ReviewCampaign(
                    CampaignId(UUID(row["id"])),
                    ProductVersionId(UUID(row["version_id"])),
                    row["name"],
                    datetime.fromisoformat(row["created_at"]),
                    bool(row["archived"]),
                )
                for row in rows
            )

    @staticmethod
    def _item(row: sqlite3.Row) -> ReviewItem:
        revision = DocumentRevision(
            UUID(row["revision_id"]), row["fingerprint"], int(row["size"]), int(row["modified_ns"])
        )
        return ReviewItem(
            ReviewItemId(UUID(row["id"])),
            CampaignId(UUID(row["campaign_id"])),
            DalId(UUID(row["dal_id"])),
            row["name"],
            row["document_version"],
            row["source_path"],
            revision,
            ReviewStatus(row["status"]),
            datetime.fromisoformat(row["last_modified"]),
        )

    def items(self, campaign_id: CampaignId) -> tuple[ReviewItem, ...]:
        with closing(self._connect()) as db, db:
            rows = db.execute(
                "SELECT * FROM review_items WHERE campaign_id=? ORDER BY name COLLATE NOCASE",
                (str(campaign_id),),
            )
            return tuple(self._item(row) for row in rows)

    def item(self, item_id: UUID) -> ReviewItem | None:
        with closing(self._connect()) as db, db:
            row = db.execute("SELECT * FROM review_items WHERE id=?", (str(item_id),)).fetchone()
            return None if row is None else self._item(row)

    def dal_id_for_path(self, source_path: str) -> DalId | None:
        with closing(self._connect()) as db, db:
            row = db.execute(
                "SELECT dal_id FROM review_items WHERE source_path=? COLLATE NOCASE "
                "ORDER BY last_modified LIMIT 1",
                (source_path,),
            ).fetchone()
        return DalId(UUID(row[0])) if row is not None else None

    def save_last_selection(self, campaign_id: CampaignId, item_id: UUID | None) -> None:
        from datetime import UTC, datetime

        with closing(self._connect()) as db, db:
            db.execute(
                """INSERT INTO campaign_selection(singleton,campaign_id,item_id,updated_at)
                VALUES(1,?,?,?) ON CONFLICT(singleton) DO UPDATE SET
                campaign_id=excluded.campaign_id,item_id=excluded.item_id,
                updated_at=excluded.updated_at""",
                (
                    str(campaign_id),
                    str(item_id) if item_id else None,
                    datetime.now(UTC).isoformat(),
                ),
            )

    def last_selection(self) -> tuple[CampaignId, UUID | None] | None:
        with closing(self._connect()) as db, db:
            row = db.execute(
                "SELECT campaign_id,item_id FROM campaign_selection WHERE singleton=1"
            ).fetchone()
        if row is None:
            return None
        return CampaignId(UUID(row[0])), UUID(row[1]) if row[1] else None


class LocalDocumentInspector:
    """Fingerprint selected DOCX files without copying or modifying them."""

    max_bytes = 256 * 1024 * 1024

    def inspect(self, path: Path) -> DocumentRevision:
        resolved = path.resolve(strict=True)
        if not resolved.is_file() or resolved.suffix.lower() != ".docx":
            raise ValueError("Sélectionnez un document DOCX existant.")
        info = resolved.stat()
        if info.st_size > self.max_bytes:
            raise ValueError("Le document dépasse la limite de 256 Mio.")
        digest = hashlib.sha256()
        with resolved.open("rb") as document:
            for chunk in iter(lambda: document.read(1024 * 1024), b""):
                digest.update(chunk)
        fingerprint = digest.hexdigest()
        return DocumentRevision(UUID(fingerprint[:32]), fingerprint, info.st_size, info.st_mtime_ns)

    def available(self, path: Path) -> bool:
        return path.is_file()
