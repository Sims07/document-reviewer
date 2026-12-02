"""Public context contract for future review findings."""

from typing import NewType
from uuid import UUID

FindingId = NewType("FindingId", UUID)
