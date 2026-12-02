"""Use cases for campaign management and document tracking."""

from collections.abc import Iterable
from pathlib import Path
from uuid import UUID

from .api import CampaignId, ProductId, ProductVersionId, ReviewItemSummary
from .domain import (
    Product,
    ProductVersion,
    ReviewCampaign,
    ReviewItem,
)
from .ports import CampaignStore, DocumentInspector, ReferenceLookup


class MissingDocumentError(FileNotFoundError):
    """The imported source is no longer available."""


class CampaignService:
    def __init__(
        self, store: CampaignStore, references: ReferenceLookup, documents: DocumentInspector
    ) -> None:
        self.store = store
        self.references = references
        self.documents = documents

    def create_product(self, name: str) -> Product:
        product = Product.create(name)
        self.store.save_product(product)
        return product

    def products(self, include_archived: bool = False) -> tuple[Product, ...]:
        return tuple(self.store.products(include_archived))

    def versions(self, product_id: ProductId) -> tuple[ProductVersion, ...]:
        return tuple(self.store.versions(product_id))

    def campaigns(self, version_id: ProductVersionId | None = None) -> tuple[ReviewCampaign, ...]:
        return tuple(self.store.campaigns(version_id))

    def save_selection(self, campaign_id: CampaignId, item_id: UUID | None = None) -> None:
        self.store.save_last_selection(campaign_id, item_id)

    def last_selection(self) -> tuple[CampaignId, UUID | None] | None:
        return self.store.last_selection()

    def rename_product(self, product_id: ProductId, name: str) -> Product:
        existing = next(
            (product for product in self.store.products(True) if product.product_id == product_id),
            None,
        )
        if existing is None:
            raise ValueError("Produit introuvable.")
        updated = Product(product_id, name.strip(), existing.archived)
        if not updated.name:
            raise ValueError("Le nom du produit est obligatoire.")
        self.store.save_product(updated)
        return updated

    def archive_product(self, product_id: ProductId) -> Product:
        existing = next(
            (product for product in self.store.products(True) if product.product_id == product_id),
            None,
        )
        if existing is None:
            raise ValueError("Produit introuvable.")
        archived = Product(existing.product_id, existing.name, True)
        self.store.save_product(archived)
        return archived

    def rename_version(self, version_id: ProductVersionId, name: str) -> ProductVersion:
        existing = next(
            (
                version
                for product in self.store.products(True)
                for version in self.store.versions(product.product_id)
                if version.version_id == version_id
            ),
            None,
        )
        clean = name.strip()
        if existing is None or not clean:
            raise ValueError("Version introuvable ou nom vide.")
        updated = ProductVersion(existing.version_id, existing.product_id, clean, existing.archived)
        self.store.save_version(updated)
        return updated

    def archive_version(self, version_id: ProductVersionId) -> ProductVersion:
        existing = next(
            (
                version
                for product in self.store.products(True)
                for version in self.store.versions(product.product_id)
                if version.version_id == version_id
            ),
            None,
        )
        if existing is None:
            raise ValueError("Version introuvable.")
        updated = ProductVersion(existing.version_id, existing.product_id, existing.name, True)
        self.store.save_version(updated)
        return updated

    def rename_campaign(self, campaign_id: CampaignId, name: str) -> ReviewCampaign:
        existing = next(
            (
                campaign
                for campaign in self.store.campaigns()
                if campaign.campaign_id == campaign_id
            ),
            None,
        )
        clean = name.strip()
        if existing is None or not clean:
            raise ValueError("Campagne introuvable ou nom vide.")
        updated = ReviewCampaign(
            existing.campaign_id, existing.version_id, clean, existing.created_at, existing.archived
        )
        self.store.save_campaign(updated)
        return updated

    def archive_campaign(self, campaign_id: CampaignId) -> ReviewCampaign:
        existing = next(
            (
                campaign
                for campaign in self.store.campaigns()
                if campaign.campaign_id == campaign_id
            ),
            None,
        )
        if existing is None:
            raise ValueError("Campagne introuvable.")
        updated = ReviewCampaign(
            existing.campaign_id, existing.version_id, existing.name, existing.created_at, True
        )
        self.store.save_campaign(updated)
        return updated

    def create_version(self, product_id: ProductId, name: str) -> ProductVersion:
        if not any(item.product_id == product_id for item in self.store.products()):
            raise ValueError("Produit introuvable.")
        version = ProductVersion.create(product_id, name)
        self.store.save_version(version)
        return version

    def create_campaign(self, version_id: ProductVersionId, name: str) -> ReviewCampaign:
        if not self.store.version_exists(version_id):
            raise ValueError("Version de produit introuvable.")
        campaign = ReviewCampaign.create(version_id, name)
        self.store.save_campaign(campaign)
        return campaign

    def import_documents(
        self, campaign_id: CampaignId, paths: Iterable[Path], document_version: str = ""
    ) -> tuple[ReviewItem, ...]:
        existing = {item.source_path.casefold() for item in self.store.items(campaign_id)}
        fingerprints = {item.revision.fingerprint for item in self.store.items(campaign_id)}
        imported: list[ReviewItem] = []
        for path in paths:
            revision = self.documents.inspect(path)
            resolved = str(path.resolve()).casefold()
            if resolved in existing or revision.fingerprint in fingerprints:
                continue
            source_path = str(path.resolve())
            dal_id = self.store.dal_id_for_path(source_path)
            item = ReviewItem.create(
                campaign_id, path.stem, document_version, path, revision, dal_id=dal_id
            )
            imported.append(item)
            existing.add(resolved)
            fingerprints.add(revision.fingerprint)
        self.store.save_items(imported)
        return tuple(imported)

    def item_opened(self, item_id: UUID) -> ReviewItem:
        item = self._required(item_id).opened()
        self.store.save_item(item)
        return item

    def set_status(self, item_id: UUID, done: bool) -> ReviewItem:
        item = self._required(item_id)
        item = item.finish() if done else item.reopen()
        self.store.save_item(item)
        return item

    def refresh_file(self, item_id: UUID) -> ReviewItem:
        item = self._required(item_id)
        try:
            revision = self.documents.inspect(Path(item.source_path))
        except FileNotFoundError as error:
            raise MissingDocumentError(
                "Fichier manquant ou déplacé. Réassociez le document."
            ) from error
        updated = item.with_revision(revision)
        if updated != item:
            self.store.save_item(updated)
        return updated

    def reattach_file(self, item_id: UUID, path: Path) -> ReviewItem:
        item = self._required(item_id)
        revision = self.documents.inspect(path)
        updated = ReviewItem(
            item.item_id,
            item.campaign_id,
            item.dal_id,
            item.name,
            item.document_version,
            str(path.resolve()),
            revision,
            item.status,
            item.last_modified,
        )
        self.store.save_item(updated)
        return updated

    def dashboard(self, campaign_id: CampaignId) -> tuple[ReviewItemSummary, ...]:
        rows = []
        for item in self.store.items(campaign_id):
            megaopex, confluence = self.references.references(item.item_id)
            rows.append(
                ReviewItemSummary(
                    item.item_id,
                    item.campaign_id,
                    item.dal_id,
                    item.name,
                    item.document_version,
                    item.revision.revision_id,
                    item.status,
                    item.last_modified,
                    self.documents.available(Path(item.source_path)),
                    megaopex is not None,
                    confluence is not None,
                )
            )
        return tuple(rows)

    def _required(self, item_id: UUID) -> ReviewItem:
        item = self.store.item(item_id)
        if item is None:
            raise ValueError("DAL introuvable dans cette campagne.")
        return item

    def get_item(self, item_id: UUID) -> ReviewItem:
        return self._required(item_id)

    def document_available(self, item_id: UUID) -> bool:
        return self.documents.available(Path(self._required(item_id).source_path))
