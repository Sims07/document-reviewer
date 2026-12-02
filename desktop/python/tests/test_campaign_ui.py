from pathlib import Path
from uuid import UUID

from document_reviewer.review_campaign.adapters import LocalDocumentInspector, SQLiteCampaignStore
from document_reviewer.review_campaign.application import CampaignService
from document_reviewer.review_campaign.ui import CampaignHome
from tests.fixtures import synthetic_docx


class References:
    def references(self, item_id: UUID) -> tuple[str | None, str | None]:
        return None, None


def test_campaign_dashboard_search_filter_and_open_keyboard(qtbot, tmp_path: Path) -> None:
    service = CampaignService(
        SQLiteCampaignStore(tmp_path / "reviews.sqlite3"), References(), LocalDocumentInspector()
    )
    product = service.create_product("Produit synthétique")
    version = service.create_version(product.product_id, "2.0")
    campaign = service.create_campaign(version.version_id, "Campagne A")
    source = synthetic_docx(tmp_path / "DAL-alphabet.docx")
    item = service.import_documents(campaign.campaign_id, [source], "v3")[0]

    home = CampaignHome(service)
    qtbot.addWidget(home)
    home.show()
    home.refresh_products()
    qtbot.waitUntil(lambda: home.table.rowCount() == 1)
    assert "1 DAL" in home.stats.text()
    assert home.progress.value() == 0
    assert home.table.item(0, 2).text() == "Disponible"
    assert home.open_button.isEnabled() is False

    home.search.setText("introuvable")
    assert home.table.rowCount() == 0
    home.search.clear()
    home.filter.setCurrentIndex(home.filter.findData("TODO"))
    assert home.table.rowCount() == 1
    home.table.selectRow(0)
    assert home.open_button.isEnabled()
    opened: list[UUID] = []
    home.open_item.connect(opened.append)
    home.open_button.click()
    assert opened == [item.item_id]
