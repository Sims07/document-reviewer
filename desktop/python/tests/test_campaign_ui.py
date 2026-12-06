from pathlib import Path
from uuid import UUID

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QHeaderView, QInputDialog

from document_reviewer.design_system import VisualState
from document_reviewer.review_campaign.adapters import LocalDocumentInspector, SQLiteCampaignStore
from document_reviewer.review_campaign.api import ReviewStatus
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
    header = home.table.horizontalHeader()
    assert header.visualIndex(3) == 1
    # A small desktop must still show a useful name to the left of the scroll.
    other_width = sum(home.table.columnWidth(i) for i in range(1, home.table.columnCount()))
    available = home.table.viewport().width() - other_width
    if header.sectionResizeMode(0) == QHeaderView.ResizeMode.Stretch:
        qtbot.waitUntil(lambda: abs(home.table.columnWidth(0) - available) <= 1)
    else:
        assert home.table.columnWidth(0) >= 174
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


def test_dashboard_statuses_remain_accessible_when_filtered(qtbot, tmp_path: Path) -> None:
    service = CampaignService(
        SQLiteCampaignStore(tmp_path / "reviews.sqlite3"), References(), LocalDocumentInspector()
    )
    product = service.create_product("Produit synthétique")
    version = service.create_version(product.product_id, "2.0")
    campaign = service.create_campaign(version.version_id, "Relecture de décembre")
    paths = [
        synthetic_docx(tmp_path / f"DAL-{i}.docx", f"<w:p><w:r><w:t>{i}</w:t></w:r></w:p>")
        for i in range(3)
    ]
    todo, working, finished = service.import_documents(campaign.campaign_id, paths)
    service.item_opened(working.item_id)
    service.set_status(finished.item_id, True)
    paths[0].unlink()

    home = CampaignHome(service)
    qtbot.addWidget(home)
    home.resize(820, 650)
    home.show()
    qtbot.waitUntil(lambda: home.table.rowCount() == 3)
    assert home.table.horizontalHeader().visualIndex(3) == 1
    assert home.table.columnWidth(0) >= 174
    assert home.progress.value() == 33
    assert home.progress.accessibleDescription() == "1 / 3 terminés"
    assert all(metric.value.text() == "1" for metric in home.metrics.values())

    states = {}
    for row in range(home.table.rowCount()):
        status = home.table.item(row, 3)
        file = home.table.item(row, 2)
        states[status.text()] = status.data(Qt.ItemDataRole.UserRole.value + 1)
        assert status.data(Qt.ItemDataRole.AccessibleTextRole) == status.text()
        if status.data(Qt.ItemDataRole.UserRole) == str(todo.item_id):
            assert file.text() == "Introuvable"
            assert file.toolTip() == "Fichier manquant ou déplacé"
            assert file.data(Qt.ItemDataRole.UserRole.value + 1) == VisualState.WARNING.value
    assert states == {
        "À traiter": VisualState.PENDING.value,
        "En cours": VisualState.PROGRESS.value,
        "Terminé": VisualState.SUCCESS.value,
    }

    home.filter.setCurrentIndex(home.filter.findData(ReviewStatus.IN_PROGRESS.value))
    assert home.table.rowCount() == 1
    assert home.table.item(0, 3).text() == "En cours"
    assert home.progress.value() == 33  # Campaign counters are not filter-dependent.
    home.search.setText("introuvable")
    assert home.table.rowCount() == 0
    assert home.empty_state.isVisible()
    assert "Aucun DAL" in home.empty_state.text()


def test_import_directory_runs_with_progress_and_refreshes_table(qtbot, tmp_path, monkeypatch):
    service = CampaignService(
        SQLiteCampaignStore(tmp_path / "reviews.sqlite3"), References(), LocalDocumentInspector()
    )
    product = service.create_product("Produit synthétique")
    version = service.create_version(product.product_id, "v1")
    campaign = service.create_campaign(version.version_id, "Campagne synthétique")
    directory = tmp_path / "documents"
    directory.mkdir()
    synthetic_docx(directory / "DAL-A.docx")
    (directory / "ignoré.txt").write_text("Texte synthétique", encoding="utf-8")
    home = CampaignHome(service)
    qtbot.addWidget(home)
    home.show()
    home.refresh_products()
    assert home.current_campaign == campaign.campaign_id
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(directory))
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("v3", True))

    home.import_directory()
    assert home.operations.cover.isVisible()
    assert home.operations.cover.title.text() == "Import des DAL"
    qtbot.waitUntil(lambda: home.operations.job is None)
    assert not home.operations.cover.isVisible()
    assert home.table.rowCount() == 1
    assert home.table.item(0, 1).text() == "v3"
    assert home.message.property("state") == "success"
