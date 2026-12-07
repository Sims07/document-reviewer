"""Ports owned by the review-findings context."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol
from uuid import UUID

from ..review_campaign.api import CampaignId, DalId
from ..review_workspace.api import DocumentRevisionId
from .domain import (
    DocumentAnchor,
    FindingPriority,
    ReadingSheet,
    ReadingSheetExport,
    ReviewFinding,
)


class PersistenceError(RuntimeError):
    """The local findings store could not complete an operation."""


class WordCommentsErrorCode(StrEnum):
    ACCESS = "DOCX-ACCESS"
    SIZE = "DOCX-SIZE"
    PACKAGE = "DOCX-PACKAGE"
    FORMAT = "DOCX-FORMAT"
    METADATA = "DOCX-METADATA"


class WordCommentsError(OSError):
    """The Word projection is incomplete; carries a shareable code, never file data."""

    def __init__(self, code: WordCommentsErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


@dataclass(frozen=True)
class PartialWordSnapshot:
    """Immutable readable rows and the exact DOCX bytes approved for partial export."""

    findings: tuple[ReviewFinding, ...]
    skipped: int
    file_sha256: str

    def __post_init__(self) -> None:
        if self.skipped <= 0:
            raise ValueError("A partial Word read must have skipped comments")


class PartialWordComments(WordCommentsError):
    """Readable remarks from this revision; callers must not export them as complete."""

    def __init__(self, findings: tuple[ReviewFinding, ...], skipped: int, file_sha256: str) -> None:
        super().__init__(WordCommentsErrorCode.METADATA)
        self.snapshot = PartialWordSnapshot(findings, skipped, file_sha256)

    @property
    def findings(self) -> tuple[ReviewFinding, ...]:
        return self.snapshot.findings

    @property
    def skipped(self) -> int:
        return self.snapshot.skipped


class FindingRepository(Protocol):
    def save(self, finding: ReviewFinding) -> None: ...

    def get(self, finding_id: UUID) -> ReviewFinding | None: ...

    def get_for_dal(
        self, campaign_id: CampaignId, dal_id: DalId, finding_id: UUID
    ) -> ReviewFinding | None: ...

    def list_for_dal(self, campaign_id: CampaignId, dal_id: DalId) -> list[ReviewFinding]: ...

    def delete(self, campaign_id: CampaignId, dal_id: DalId, finding_id: UUID) -> None: ...


class ExportWriter(Protocol):
    def write(self, sheet: ReadingSheet, destination: Path, overwrite: bool = False) -> Path: ...


class ReviewerProfileStore(Protocol):
    def get_name(self) -> str: ...

    def set_name(self, name: str) -> None: ...


class ReviewFindingService(Protocol):
    def create(
        self,
        *,
        campaign_id: CampaignId,
        dal_id: DalId,
        revision_id: DocumentRevisionId,
        text: str,
        priority: FindingPriority | None = None,
        jira_reference: str | None = None,
        anchor: DocumentAnchor | None = None,
        reviewer_name: str | None = None,
    ) -> ReviewFinding: ...

    def update(
        self,
        campaign_id: CampaignId,
        dal_id: DalId,
        finding_id: UUID,
        *,
        text: str,
        priority: FindingPriority | None,
        jira_reference: str | None,
        anchor: DocumentAnchor | None,
        reviewer_name: str,
        revision_id: DocumentRevisionId,
    ) -> ReviewFinding: ...

    def delete(self, campaign_id: CampaignId, dal_id: DalId, finding_id: UUID) -> None: ...

    def list_for_dal(self, campaign_id: CampaignId, dal_id: DalId) -> list[ReviewFinding]: ...

    def set_reviewer_profile(self, name: str) -> None: ...

    def get_reviewer_profile(self) -> str: ...

    def export_dal(
        self,
        *,
        campaign_id: CampaignId,
        dal_id: DalId,
        source_filename: str,
        destination: Path,
        writer: ExportWriter,
        overwrite: bool = False,
        bo_fo_override: str | None = None,
        version_override: str | None = None,
        confirmed_partial: PartialWordSnapshot | None = None,
    ) -> Path: ...

    def export_campaign(
        self,
        *,
        campaign_id: CampaignId,
        dal_sources: list[tuple[DalId, str]],
        destination_directory: Path,
        writer: ExportWriter,
        overwrite: bool = False,
    ) -> list[ReadingSheetExport]: ...
