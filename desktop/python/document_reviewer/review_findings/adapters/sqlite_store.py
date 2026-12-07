"""SQLite persistence owned exclusively by the review-findings context."""

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import UUID

from ...review_campaign.api import CampaignId, DalId
from ...review_workspace.api import DocumentLocation, DocumentRevisionId, Pagination
from ..domain import (
    DocumentAnchor,
    FindingId,
    FindingOrigin,
    FindingPriority,
    PageProvenance,
    Reviewer,
    ReviewFinding,
)
from ..ports import PersistenceError


class SQLiteFindingStore:
    """Stores findings and the local reviewer profile in a private SQLite file."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _migrate(self) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
            )
            current = connection.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
            if current is None:
                connection.execute("INSERT INTO schema_version(version) VALUES (1)")
            elif current["version"] != 1:
                raise PersistenceError("Unsupported review-findings database version")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS review_findings (
                    finding_id TEXT PRIMARY KEY,
                    campaign_id TEXT NOT NULL,
                    dal_id TEXT NOT NULL,
                    revision_id TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    modified_at TEXT NOT NULL,
                    priority TEXT,
                    jira_reference TEXT,
                    anchor_json TEXT,
                    finding_text TEXT NOT NULL
                )"""
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS ix_findings_campaign_dal "
                "ON review_findings(campaign_id, dal_id, created_at, finding_id)"
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS reviewer_profile (
                    profile_id INTEGER PRIMARY KEY CHECK(profile_id = 1),
                    reviewer_name TEXT NOT NULL
                )"""
            )

    def save(self, finding: ReviewFinding) -> None:
        if finding.origin is not FindingOrigin.MANUAL:
            raise PersistenceError("Les commentaires Word restent dans leur document.")
        created, modified = finding.created_at, finding.modified_at
        if created is None or modified is None:
            raise PersistenceError("Dates requises pour une remarque locale.")
        try:
            with closing(self._connect()) as connection, connection:
                connection.execute(
                    """INSERT INTO review_findings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(finding_id) DO UPDATE SET
                        campaign_id=excluded.campaign_id,
                        dal_id=excluded.dal_id,
                        revision_id=excluded.revision_id,
                        reviewer=excluded.reviewer,
                        created_at=excluded.created_at,
                        modified_at=excluded.modified_at,
                        priority=excluded.priority,
                        jira_reference=excluded.jira_reference,
                        anchor_json=excluded.anchor_json,
                        finding_text=excluded.finding_text""",
                    (
                        str(finding.id),
                        str(finding.campaign_id),
                        str(finding.dal_id),
                        str(finding.revision_id),
                        finding.reviewer.name,
                        created.isoformat(),
                        modified.isoformat(),
                        finding.priority.value if finding.priority else None,
                        finding.jira_reference,
                        _serialize_anchor(finding.anchor),
                        finding.text,
                    ),
                )
        except sqlite3.Error as error:
            raise PersistenceError("Could not save the review finding") from error

    def get(self, finding_id: UUID) -> ReviewFinding | None:
        try:
            with closing(self._connect()) as connection, connection:
                row = connection.execute(
                    "SELECT * FROM review_findings WHERE finding_id = ?", (str(finding_id),)
                ).fetchone()
        except sqlite3.Error as error:
            raise PersistenceError("Could not read the review finding") from error
        return _deserialize_finding(row) if row is not None else None

    def get_for_dal(
        self, campaign_id: CampaignId, dal_id: DalId, finding_id: UUID
    ) -> ReviewFinding | None:
        try:
            with closing(self._connect()) as connection, connection:
                row = connection.execute(
                    """SELECT * FROM review_findings
                    WHERE campaign_id = ? AND dal_id = ? AND finding_id = ?""",
                    (str(campaign_id), str(dal_id), str(finding_id)),
                ).fetchone()
        except sqlite3.Error as error:
            raise PersistenceError("Could not read the review finding") from error
        return _deserialize_finding(row) if row is not None else None

    def list_for_dal(self, campaign_id: CampaignId, dal_id: DalId) -> list[ReviewFinding]:
        try:
            with closing(self._connect()) as connection, connection:
                rows = connection.execute(
                    """SELECT * FROM review_findings
                    WHERE campaign_id = ? AND dal_id = ?
                    ORDER BY created_at, finding_id""",
                    (str(campaign_id), str(dal_id)),
                ).fetchall()
        except sqlite3.Error as error:
            raise PersistenceError("Could not list review findings") from error
        return [_deserialize_finding(row) for row in rows]

    def delete(self, campaign_id: CampaignId, dal_id: DalId, finding_id: UUID) -> None:
        try:
            with closing(self._connect()) as connection, connection:
                connection.execute(
                    """DELETE FROM review_findings
                    WHERE campaign_id = ? AND dal_id = ? AND finding_id = ?""",
                    (str(campaign_id), str(dal_id), str(finding_id)),
                )
        except sqlite3.Error as error:
            raise PersistenceError("Could not delete the review finding") from error

    def get_name(self) -> str:
        with closing(self._connect()) as connection, connection:
            row = connection.execute(
                "SELECT reviewer_name FROM reviewer_profile WHERE profile_id = 1"
            ).fetchone()
        return row[0] if row is not None else ""

    def set_name(self, name: str) -> None:
        normalized = name.strip()
        if not normalized or len(normalized) > 200:
            raise ValueError("Reviewer name must contain 1 to 200 characters")
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """INSERT INTO reviewer_profile(profile_id, reviewer_name) VALUES (1, ?)
                ON CONFLICT(profile_id) DO UPDATE SET reviewer_name=excluded.reviewer_name""",
                (normalized,),
            )


def default_database_path() -> Path:
    """Return a per-user local-data path; no document content is stored in the repository."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "DocumentReviewer" / "review-findings.sqlite3"
    return Path.home() / ".local" / "share" / "DocumentReviewer" / "review-findings.sqlite3"


def _serialize_anchor(anchor: DocumentAnchor | None) -> str | None:
    if anchor is None:
        return None
    location = anchor.location
    data = {
        "revision_id": str(anchor.revision_id),
        "page": anchor.page,
        "page_provenance": anchor.page_provenance.value if anchor.page_provenance else None,
        "paragraph": anchor.paragraph,
        "excerpt": anchor.excerpt,
        "logical_position": anchor.logical_position,
        "location": (
            {
                "revision_id": str(location.revision_id),
                "pagination": location.pagination.value,
                "page": location.page,
                "start": location.start,
                "length": location.length,
            }
            if location is not None
            else None
        ),
    }
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _deserialize_finding(row: sqlite3.Row) -> ReviewFinding:
    try:
        return ReviewFinding(
            id=FindingId(UUID(row["finding_id"])),
            campaign_id=CampaignId(UUID(row["campaign_id"])),
            dal_id=DalId(UUID(row["dal_id"])),
            revision_id=DocumentRevisionId(UUID(row["revision_id"])),
            reviewer=Reviewer(row["reviewer"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            modified_at=datetime.fromisoformat(row["modified_at"]),
            priority=FindingPriority(row["priority"]) if row["priority"] else None,
            jira_reference=row["jira_reference"],
            anchor=_deserialize_anchor(row["anchor_json"]),
            text=row["finding_text"],
        )
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise PersistenceError("Stored review finding is invalid") from error


def _deserialize_anchor(payload: str | None) -> DocumentAnchor | None:
    if payload is None:
        return None
    data = json.loads(payload)
    location_data = data["location"]
    location = (
        DocumentLocation(
            revision_id=DocumentRevisionId(UUID(location_data["revision_id"])),
            pagination=Pagination(location_data["pagination"]),
            page=location_data["page"],
            start=location_data["start"],
            length=location_data["length"],
        )
        if location_data is not None
        else None
    )
    provenance = data["page_provenance"]
    return DocumentAnchor(
        revision_id=DocumentRevisionId(UUID(data["revision_id"])),
        location=location,
        page=data["page"],
        page_provenance=PageProvenance(provenance) if provenance else None,
        paragraph=data["paragraph"],
        excerpt=data["excerpt"],
        logical_position=data["logical_position"],
    )
