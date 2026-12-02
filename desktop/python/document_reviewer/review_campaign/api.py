"""Public identifiers owned by campaign management."""

from typing import NewType
from uuid import UUID

CampaignId = NewType("CampaignId", UUID)
DalId = NewType("DalId", UUID)
