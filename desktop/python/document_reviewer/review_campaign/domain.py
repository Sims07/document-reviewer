"""Pure campaign and document lifecycle rules."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from .api import CampaignId, DalId, ProductId, ProductVersionId, ReviewItemId, ReviewStatus


def now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Product:
    product_id: ProductId
    name: str
    archived: bool = False

    @classmethod
    def create(cls, name: str) -> "Product":
        clean = name.strip()
        if not clean:
            raise ValueError("Le nom du produit est obligatoire.")
        return cls(ProductId(uuid4()), clean)


@dataclass(frozen=True)
class ProductVersion:
    version_id: ProductVersionId
    product_id: ProductId
    name: str
    archived: bool = False

    @classmethod
    def create(cls, product_id: ProductId, name: str) -> "ProductVersion":
        clean = name.strip()
        if not clean:
            raise ValueError("La version du produit est obligatoire.")
        return cls(ProductVersionId(uuid4()), product_id, clean)


@dataclass(frozen=True)
class ReviewCampaign:
    campaign_id: CampaignId
    version_id: ProductVersionId
    name: str
    created_at: datetime = field(default_factory=now)
    archived: bool = False

    @classmethod
    def create(cls, version_id: ProductVersionId, name: str) -> "ReviewCampaign":
        clean = name.strip()
        if not clean:
            raise ValueError("Le nom de la campagne est obligatoire.")
        return cls(CampaignId(uuid4()), version_id, clean)


@dataclass(frozen=True)
class DocumentRevision:
    revision_id: UUID
    fingerprint: str
    size: int
    modified_ns: int


@dataclass(frozen=True)
class ReviewItem:
    item_id: ReviewItemId
    campaign_id: CampaignId
    dal_id: DalId
    name: str
    document_version: str
    source_path: str
    revision: DocumentRevision
    status: ReviewStatus = ReviewStatus.TODO
    last_modified: datetime = field(default_factory=now)

    @classmethod
    def create(
        cls,
        campaign_id: CampaignId,
        name: str,
        document_version: str,
        source_path: Path,
        revision: DocumentRevision,
        dal_id: DalId | None = None,
    ) -> "ReviewItem":
        clean = name.strip()
        if not clean:
            raise ValueError("Le nom du DAL est obligatoire.")
        path = str(source_path.resolve())
        return cls(
            ReviewItemId(uuid4()),
            campaign_id,
            dal_id or DalId(uuid4()),
            clean,
            document_version.strip(),
            path,
            revision,
        )

    def opened(self) -> "ReviewItem":
        if self.status is ReviewStatus.TODO:
            return self._with_status(ReviewStatus.IN_PROGRESS)
        return self

    def finish(self) -> "ReviewItem":
        if self.status is ReviewStatus.DONE:
            return self
        return self._with_status(ReviewStatus.DONE)

    def reopen(self) -> "ReviewItem":
        if self.status is not ReviewStatus.DONE:
            return self
        return self._with_status(ReviewStatus.IN_PROGRESS)

    def with_revision(self, revision: DocumentRevision) -> "ReviewItem":
        if revision.fingerprint == self.revision.fingerprint:
            return self
        return ReviewItem(
            self.item_id,
            self.campaign_id,
            self.dal_id,
            self.name,
            self.document_version,
            self.source_path,
            revision,
            ReviewStatus.IN_PROGRESS,
            now(),
        )

    def _with_status(self, status: ReviewStatus) -> "ReviewItem":
        return ReviewItem(
            self.item_id,
            self.campaign_id,
            self.dal_id,
            self.name,
            self.document_version,
            self.source_path,
            self.revision,
            status,
            now(),
        )
