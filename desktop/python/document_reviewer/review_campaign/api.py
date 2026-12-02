"""Stable public identifiers and read contracts owned by campaign management."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import NewType
from uuid import UUID

ProductId = NewType("ProductId", UUID)
ProductVersionId = NewType("ProductVersionId", UUID)
CampaignId = NewType("CampaignId", UUID)
DalId = NewType("DalId", UUID)
ReviewItemId = NewType("ReviewItemId", UUID)


class ReviewStatus(StrEnum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"


@dataclass(frozen=True)
class ReviewItemSummary:
    item_id: ReviewItemId
    campaign_id: CampaignId
    dal_id: DalId
    name: str
    document_version: str
    revision_id: UUID
    status: ReviewStatus
    last_modified: datetime
    source_available: bool
    has_megaopex_reference: bool
    has_confluence_reference: bool
