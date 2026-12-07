"""Pure review-finding concepts and export ordering rules."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import NewType
from uuid import UUID, uuid4

from ..review_campaign.api import CampaignId, DalId
from ..review_workspace.api import DocumentLocation, DocumentRevisionId

FindingId = NewType("FindingId", UUID)


class FindingPriority(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"
    P5 = "P5"
    P6 = "P6"
    P7 = "P7"
    P8 = "P8"
    P9 = "P9"


class FindingOrigin(StrEnum):
    MANUAL = "manual"
    WORD = "word"


class PageProvenance(StrEnum):
    WORD = "word"
    PDF = "pdf"
    MANUAL = "manual"
    ESTIMATED = "estimated"


class AnchorState(StrEnum):
    CURRENT = "current"
    CHECK_REQUIRED = "check-required"
    UNAVAILABLE = "unavailable"
    GENERAL = "general"


@dataclass(frozen=True)
class Reviewer:
    name: str

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Reviewer name cannot be empty")
        if len(self.name) > 200:
            raise ValueError("Reviewer name is too long")


@dataclass(frozen=True)
class DocumentAnchor:
    revision_id: DocumentRevisionId
    location: DocumentLocation | None = None
    page: int | None = None
    page_provenance: PageProvenance | None = None
    paragraph: str | None = None
    excerpt: str | None = None
    logical_position: int | None = None

    def __post_init__(self) -> None:
        if self.location is not None and self.location.revision_id != self.revision_id:
            raise ValueError("Location and anchor must reference the same document revision")
        if self.page is not None and self.page < 1:
            raise ValueError("Page numbers start at one")
        if self.page_provenance in {PageProvenance.WORD, PageProvenance.PDF}:
            raise ValueError("Exact pagination provenance comes from DocumentLocation")
        if self.location is None and self.page is None and self.page_provenance is not None:
            raise ValueError("Page provenance requires a page number")
        if self.page is not None and self.page_provenance is None and self.location is None:
            raise ValueError("A manually supplied page needs explicit provenance")
        if self.logical_position is not None and self.logical_position < 0:
            raise ValueError("Logical document position cannot be negative")
        if self.paragraph is not None and len(self.paragraph) > 200:
            raise ValueError("Paragraph reference is too long")
        if self.excerpt is not None and len(self.excerpt) > 5_000:
            raise ValueError("Selected excerpt is too long")

    @property
    def page_number(self) -> int | None:
        if self.page is not None and self.page_provenance is not None:
            return self.page
        return self.location.page if self.location is not None else self.page

    @property
    def provenance(self) -> PageProvenance | None:
        if self.page_provenance is not None:
            return self.page_provenance
        if self.location is None:
            return self.page_provenance
        return (
            PageProvenance.WORD
            if self.location.pagination.value == "word-export"
            else PageProvenance.PDF
        )

    def state_for(self, current_revision: DocumentRevisionId) -> AnchorState:
        if self.revision_id != current_revision:
            return AnchorState.CHECK_REQUIRED
        if self.location is not None or self.page is not None or self.logical_position is not None:
            return AnchorState.CURRENT
        return AnchorState.GENERAL


@dataclass(frozen=True)
class ReviewFinding:
    id: FindingId
    campaign_id: CampaignId
    dal_id: DalId
    revision_id: DocumentRevisionId
    reviewer: Reviewer
    created_at: datetime | None
    modified_at: datetime | None
    priority: FindingPriority | None
    jira_reference: str | None
    anchor: DocumentAnchor | None
    text: str
    origin: FindingOrigin = FindingOrigin.MANUAL
    word_body: str | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.anchor is not None and self.anchor.revision_id != self.revision_id:
            raise ValueError("Finding and anchor must reference the same document revision")
        created, modified = self.created_at, self.modified_at
        if created is None or modified is None:
            if self.origin is not FindingOrigin.WORD or created is not None or modified is not None:
                raise ValueError("Finding timestamps are required")
        else:
            has_zone = created.utcoffset() is not None
            if has_zone != (modified.utcoffset() is not None) or (
                self.origin is FindingOrigin.MANUAL and not has_zone
            ):
                raise ValueError("Finding timestamps must agree on timezone awareness")
            if modified < created:
                raise ValueError("Modification date cannot precede creation date")
        if self.priority is not None and not isinstance(self.priority, FindingPriority):
            raise ValueError("Priority must be one of P0 to P9")
        if not self.text.strip():
            raise ValueError("Finding text cannot be empty")
        if len(self.text) > 20_000:
            raise ValueError("Finding text is too long")
        if self.jira_reference is not None and len(self.jira_reference) > 200:
            raise ValueError("JIRA reference is too long")

    @classmethod
    def create(
        cls,
        *,
        campaign_id: CampaignId,
        dal_id: DalId,
        revision_id: DocumentRevisionId,
        reviewer: Reviewer,
        created_at: datetime,
        priority: FindingPriority | None,
        jira_reference: str | None,
        anchor: DocumentAnchor | None,
        text: str,
    ) -> "ReviewFinding":
        return cls(
            FindingId(uuid4()),
            campaign_id,
            dal_id,
            revision_id,
            reviewer,
            created_at,
            created_at,
            priority,
            jira_reference,
            anchor,
            text.strip(),
        )


@dataclass(frozen=True)
class ReadingSheetMetadata:
    bo_fo: str
    dal_version: str


@dataclass(frozen=True)
class ReadingSheetRow:
    reference: int
    finding: ReviewFinding
    page_and_paragraph: str
    applicable_content: str


@dataclass(frozen=True)
class ReadingSheet:
    metadata: ReadingSheetMetadata
    rows: tuple[ReadingSheetRow, ...]
    skipped_word_comments: int = 0


@dataclass(frozen=True)
class ReadingSheetExport:
    path: str
    campaign_id: CampaignId
    dal_id: DalId
    finding_count: int


def export_order(finding: ReviewFinding) -> tuple[int, int, str, str]:
    """Stable document order: page, logical position, creation time, internal ID."""
    anchor = finding.anchor
    page = anchor.page_number if anchor is not None else None
    location = anchor.location if anchor is not None else None
    position = (
        location.start
        if location is not None and location.start is not None
        else anchor.logical_position
        if anchor is not None and anchor.logical_position is not None
        else 2**63
    )
    return (
        page if page is not None else 2**31,
        position,
        finding.created_at.isoformat() if finding.created_at is not None else "\uffff",
        str(finding.id),
    )
