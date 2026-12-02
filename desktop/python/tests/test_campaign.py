import sqlite3
from pathlib import Path
from uuid import UUID

import pytest

from document_reviewer.review_campaign.adapters import LocalDocumentInspector, SQLiteCampaignStore
from document_reviewer.review_campaign.api import ReviewStatus
from document_reviewer.review_campaign.application import CampaignService
from document_reviewer.review_campaign.domain import Product, ProductVersion, ReviewCampaign
from tests.fixtures import synthetic_docx


class References:
    def references(self, item_id: UUID) -> tuple[str | None, str | None]:
        return None, None


def setup_service(
    tmp_path: Path,
) -> tuple[CampaignService, Product, ProductVersion, ReviewCampaign]:
    service = CampaignService(
        SQLiteCampaignStore(tmp_path / "reviews.sqlite3"), References(), LocalDocumentInspector()
    )
    product = service.create_product("Produit synthétique")
    version = service.create_version(product.product_id, "2.0")
    campaign = service.create_campaign(version.version_id, "Relecture synthétique")
    return service, product, version, campaign


def test_campaign_import_status_revision_and_restart(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "dal-synthetique.docx")
    service, _product, _version, campaign = setup_service(tmp_path)
    imported = service.import_documents(campaign.campaign_id, [source], "v1")
    assert len(imported) == 1
    item = imported[0]
    assert item.status is ReviewStatus.TODO

    reopened = CampaignService(
        SQLiteCampaignStore(tmp_path / "reviews.sqlite3"), References(), LocalDocumentInspector()
    )
    current = reopened.item_opened(item.item_id)
    reopened.save_selection(campaign.campaign_id, item.item_id)
    assert reopened.last_selection() == (campaign.campaign_id, item.item_id)
    assert current.status is ReviewStatus.IN_PROGRESS
    assert reopened.set_status(item.item_id, True).status is ReviewStatus.DONE
    assert reopened.set_status(item.item_id, False).status is ReviewStatus.IN_PROGRESS

    source.write_bytes(source.read_bytes() + b"revision")
    changed = reopened.refresh_file(item.item_id)
    assert changed.revision.fingerprint != item.revision.fingerprint
    assert changed.revision.revision_id != item.revision.revision_id
    assert changed.status is ReviewStatus.IN_PROGRESS
    assert len(reopened.dashboard(campaign.campaign_id)) == 1


def test_duplicate_is_detected_and_skipped_in_same_campaign(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "dal-synthetique.docx")
    service, _product, _version, campaign = setup_service(tmp_path)
    assert len(service.import_documents(campaign.campaign_id, [source])) == 1
    assert service.import_documents(campaign.campaign_id, [source]) == ()
    assert len(service.dashboard(campaign.campaign_id)) == 1


def test_same_document_is_independent_between_campaigns(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "dal-synthetique.docx")
    service, _product, version, first = setup_service(tmp_path)
    second = service.create_campaign(version.version_id, "Campagne suivante")
    one = service.import_documents(first.campaign_id, [source])[0]
    two = service.import_documents(second.campaign_id, [source])[0]
    service.set_status(one.item_id, True)
    assert one.item_id != two.item_id
    assert one.dal_id == two.dal_id
    with sqlite3.connect(tmp_path / "reviews.sqlite3") as db:
        history = db.execute(
            "SELECT item_id FROM document_revisions WHERE fingerprint=?",
            (one.revision.fingerprint,),
        ).fetchall()
    assert {row[0] for row in history} == {str(one.item_id), str(two.item_id)}
    assert service.dashboard(first.campaign_id)[0].status is ReviewStatus.DONE
    assert service.dashboard(second.campaign_id)[0].status is ReviewStatus.TODO


def test_missing_document_can_be_reattached(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "original.docx")
    service, _product, _version, campaign = setup_service(tmp_path)
    item = service.import_documents(campaign.campaign_id, [source])[0]
    source.unlink()
    with pytest.raises(FileNotFoundError):
        service.refresh_file(item.item_id)
    assert service.dashboard(campaign.campaign_id)[0].source_available is False
    moved = synthetic_docx(tmp_path / "deplace.docx")
    fixed = service.reattach_file(item.item_id, moved)
    assert fixed.source_path == str(moved.resolve())
    assert fixed.item_id == item.item_id
    assert fixed.dal_id == item.dal_id
    assert service.dashboard(campaign.campaign_id)[0].source_available is True


def test_empty_campaign_names_and_unknown_versions_are_rejected(tmp_path: Path) -> None:
    service = CampaignService(
        SQLiteCampaignStore(tmp_path / "reviews.sqlite3"), References(), LocalDocumentInspector()
    )
    with pytest.raises(ValueError):
        service.create_product("  ")
    with pytest.raises(ValueError):
        service.create_campaign(UUID("00000000-0000-0000-0000-000000000001"), "Campagne")


def test_rename_and_archive_are_non_destructive(tmp_path: Path) -> None:
    service, product, version, campaign = setup_service(tmp_path)
    assert service.rename_product(product.product_id, "Produit renommé").name == "Produit renommé"
    assert service.rename_version(version.version_id, "3.0").name == "3.0"
    assert service.rename_campaign(campaign.campaign_id, "Historique").name == "Historique"
    archived = service.archive_campaign(campaign.campaign_id)
    assert archived.archived
    assert service.campaigns()[0].campaign_id == campaign.campaign_id
    assert service.campaigns()[0].archived


def test_campaign_store_migrates_from_previous_schema_version(tmp_path: Path) -> None:
    database = tmp_path / "reviews.sqlite3"
    SQLiteCampaignStore(database)
    with sqlite3.connect(database) as db:
        db.execute("DROP TABLE campaign_selection")
        db.execute("UPDATE campaign_schema SET version=1")
    migrated = SQLiteCampaignStore(database)
    assert migrated.last_selection() is None
