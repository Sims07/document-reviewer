from pathlib import Path
from uuid import UUID
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QObject, Qt, QUrl
from PySide6.QtGui import QPainter, QPdfWriter
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QSplitter

from document_reviewer.review_campaign.adapters import LocalDocumentInspector, SQLiteCampaignStore
from document_reviewer.review_campaign.application import CampaignService
from document_reviewer.review_workspace.adapters import SQLiteReferenceCatalog
from document_reviewer.review_workspace.browser import SourcePage
from document_reviewer.review_workspace.docx_ui import PreviewPage, preview_resource_allowed
from document_reviewer.review_workspace.navigation import origin
from document_reviewer.review_workspace.source_ui import SourcePanel
from document_reviewer.shell import Workspace
from package_desktop import build
from tests.fixtures import synthetic_docx


@pytest.mark.parametrize(
    "address",
    [
        "https://user@example.invalid",
        "https://example.invalid:0",
        "http://example.invalid",
        "file:///test",
        "javascript:void(0)",
        "https://example.invalid\\@other.invalid",
    ],
)
def test_reject_unsafe_url(address):
    with pytest.raises(ValueError):
        origin(address)


@pytest.fixture
def workspace(qtbot):
    owner = QObject()
    window = Workspace(owner)
    qtbot.addWidget(window)
    yield window
    # Qt requires a profile to outlive its pages.
    window.destroy()
    from shiboken6 import delete

    delete(window)
    delete(owner)


def test_native_splitters_and_profiles(workspace):
    assert [split.count() for split in workspace.findChildren(QSplitter)] == [2, 2]
    pages = [view.page() for view in workspace.findChildren(QWebEngineView)]
    first, second = [page for page in pages if isinstance(page, SourcePage)]
    preview = next(page for page in pages if isinstance(page, PreviewPage))
    assert preview.profile().isOffTheRecord()
    assert preview.profile() is not first.profile()
    assert preview.profile() is not second.profile()
    assert not preview_resource_allowed(QUrl("https://example.invalid"))
    assert not preview_resource_allowed(QUrl("file:///private.pdf"))
    assert not preview_resource_allowed(QUrl("review-docx://local/private.pdf"))
    assert not preview.acceptNavigationRequest(
        QUrl("https://example.invalid"),
        QWebEnginePage.NavigationType.NavigationTypeLinkClicked,
        True,
    )
    assert isinstance(first, SourcePage)
    assert first.profile().isOffTheRecord() and second.profile().isOffTheRecord()
    assert first.profile() is not second.profile()
    first.policy.add({("example.invalid", 443)})
    navigation = QWebEnginePage.NavigationType.NavigationTypeRedirect
    assert first.acceptNavigationRequest(QUrl("https://example.invalid/path"), navigation, True)
    assert not second.acceptNavigationRequest(
        QUrl("https://example.invalid/path"), navigation, True
    )
    assert not first.acceptNavigationRequest(QUrl("file:///private.pdf"), navigation, True)
    assert first.chooseFiles(QWebEnginePage.FileSelectionMode.FileSelectOpen, [], []) == []


def test_source_panel_error_and_zoom(workspace):
    panel = workspace.findChildren(SourcePanel)[0]
    panel.address.setText("http://example.invalid")
    panel.open_address()
    assert panel.message.property("state") == "error"
    panel.zoom(50)
    assert panel.view.zoomFactor() == 2.5


def test_switching_document_clears_previous_reference(workspace):
    panel = workspace.sources["megaopex"]
    first, second = UUID(int=1), UUID(int=2)
    panel.select_item(first, "https://example.invalid/dal/one")
    assert panel.item_id == first
    panel.select_item(second, None)
    assert panel.item_id == second
    assert panel.address.text() == ""
    assert panel.view.url().toString() == "about:blank"
    assert not panel.view.history().canGoBack()


def write_pdf(path: Path) -> None:
    writer = QPdfWriter(str(path))
    painter = QPainter(writer)
    painter.drawText(100, 100, "Synthetic one")
    writer.newPage()
    painter.drawText(100, 100, "Synthetic two")
    painter.end()


def test_reader_repositions_and_selects_text(workspace, qtbot, tmp_path):
    panel = workspace.document
    reader = panel.reader
    path = tmp_path / "synthetic.pdf"
    write_pdf(path)
    panel.load(path, False)
    qtbot.waitUntil(lambda: panel.job is None)
    assert "PDF source" in panel.message.text()
    assert reader.page.maximum() == 2
    reader.page.setValue(2)
    assert reader.view.pageNavigator().currentPage() == 1
    reader.text.selectAll()
    assert "Synthetic two" in reader.text.textCursor().selectedText()
    panel.load(synthetic_docx(tmp_path / "synthetic.docx"), False)
    qtbot.waitUntil(lambda: panel.job is None and not panel.preview_pending, timeout=70_000)
    assert "pagination indicative" in panel.message.text()
    assert reader.tabs.currentWidget() is reader.preview
    assert not reader.page.isEnabled()
    assert reader.text.toPlainText() == "DAL synthétique"


def test_workspace_restores_selected_campaign_and_dal(qtbot, tmp_path):
    database = tmp_path / "reviews.sqlite3"

    class NoReferences:
        def references(self, item_id):
            return None, None

    service = CampaignService(
        SQLiteCampaignStore(database), NoReferences(), LocalDocumentInspector()
    )
    product = service.create_product("Produit synthétique")
    version = service.create_version(product.product_id, "2.0")
    campaign = service.create_campaign(version.version_id, "Reprise après fermeture")
    source = synthetic_docx(tmp_path / "dal-synthetique.docx")
    item = service.import_documents(campaign.campaign_id, [source])[0]
    service.save_selection(campaign.campaign_id, item.item_id)
    references = SQLiteReferenceCatalog(database)
    references.save_reference(
        "megaopex", item.item_id, "https://example.invalid/catalogue/dal", "DAL"
    )
    references.save_reference("confluence", item.item_id, "https://example.invalid/wiki/dal", "DAL")

    owner = QObject()
    window = Workspace(owner, database)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitUntil(lambda: window.current_id == item.item_id)
    qtbot.waitUntil(lambda: window.document.job is None)
    assert window.stack.currentIndex() == 1
    assert window.current_selection is not None
    assert window.current_selection.revision_id == item.revision.revision_id
    assert "Reprise après fermeture" in window.navigation_label.text()
    assert window.sources["megaopex"].address.text() == "https://example.invalid/catalogue/dal"
    assert window.sources["confluence"].address.text() == "https://example.invalid/wiki/dal"
    assert window.reader.text.toPlainText() == "DAL synthétique"
    for source_panel in window.sources.values():
        source_panel.view.stop()
    window.destroy()
    from shiboken6 import delete

    delete(window)
    delete(owner)


def test_package_is_reproducible(tmp_path):
    first = build(tmp_path / "one")
    second = build(tmp_path / "two")
    assert first.read_bytes() == second.read_bytes()
    with ZipFile(first) as archive:
        names = {path.split("/", 1)[1] for path in archive.namelist()}
    assert {
        "Install.cmd",
        "Start.cmd",
        "WINDOWS.md",
        "requirements.lock",
        "document_reviewer/__main__.py",
        "document_reviewer/preview_assets/preview.js",
    } <= names
    assert all(name.startswith("document_reviewer/") or "/" not in name for name in names)


def test_splitter_keyboard(workspace, qtbot):
    workspace.stack.setCurrentIndex(1)
    workspace.show()
    horizontal = workspace.findChildren(QSplitter)[0]
    handle = horizontal.handle(1)
    low, high = horizontal.getRange(1)
    assert high - low > 24
    horizontal.setSizes([(low + high) // 2, horizontal.width() - (low + high) // 2])
    before = horizontal.sizes()
    qtbot.keyClick(handle, Qt.Key.Key_Right)
    assert horizontal.sizes()[0] > before[0]


def test_document_load_error_is_visible(workspace, qtbot, tmp_path):
    panel = workspace.document
    panel.load(tmp_path / "missing.pdf", False)
    qtbot.waitUntil(lambda: panel.job is None)
    assert panel.message.property("state") == "error"
    assert panel.open_button.isEnabled()


def test_rich_docx_with_field_and_table(workspace, qtbot, tmp_path):
    panel = workspace.document
    reader = panel.reader
    source = synthetic_docx(
        tmp_path / "rich.docx",
        '<w:p><w:fldSimple w:instr="PAGE"><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p>'
        "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Cellule fictive</w:t></w:r></w:p>"
        "</w:tc></w:tr></w:tbl>",
    )
    before = source.read_bytes()
    panel.load(source, False)
    qtbot.waitUntil(lambda: panel.job is None and not panel.preview_pending, timeout=70_000)
    assert panel.message.property("state") == "success"
    results = []
    reader.preview.view.page().runJavaScript(
        "document.querySelector('iframe').getAttribute('sandbox') === '' && "
        "document.querySelector('iframe').srcdoc.includes('<table') && "
        "document.querySelector('iframe').srcdoc.includes('Cellule fictive')",
        results.append,
    )
    qtbot.waitUntil(lambda: bool(results))
    assert results == [True]
    assert source.read_bytes() == before
