from pathlib import Path
from uuid import UUID

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView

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

    home = CampaignHome(service, lambda campaign_id, dal_id: 3)
    qtbot.addWidget(home)
    home.resize(1440, 800)
    home.show()
    home.refresh_products()
    qtbot.waitUntil(lambda: home.table.rowCount() == 1)
    assert "1 DAL" in home.stats.text()
    assert home.progress.value() == 0
    assert home.table.item(0, 2).text() == "Disponible"
    assert home.table.item(0, 6).text() == "3"
    assert home.open_button.isEnabled() is False
    assert home.table.horizontalHeader().sectionResizeMode(0) == QHeaderView.ResizeMode.Stretch
    # The Windows runner may constrain the top-level window to a smaller desktop.
    other_width = sum(home.table.columnWidth(i) for i in range(1, home.table.columnCount()))
    available = home.table.viewport().width() - other_width
    expected = max(home.table.horizontalHeader().minimumSectionSize(), available)
    qtbot.waitUntil(lambda: abs(home.table.columnWidth(0) - expected) <= 1)
    assert home.table.item(0, 0).toolTip() == home.table.item(0, 0).text()
    assert home.open_button.property("primary") is True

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
    home.table.setCurrentCell(0, 0)
    home.table.setFocus()
    qtbot.keyClick(home.table, Qt.Key.Key_Return)
    assert opened == [item.item_id, item.item_id]
