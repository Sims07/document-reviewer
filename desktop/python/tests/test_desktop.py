import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QObject, Qt, QUrl
from PySide6.QtGui import QPainter, QPdfWriter
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEnginePage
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
def workspace(qtbot, tmp_path):
    owner = QObject()
    window = Workspace(owner, tmp_path / "reviews.sqlite3")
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


@dataclass
class LoadEvent:
    address: str
    result: QWebEngineLoadingInfo.LoadStatus
    domain: QWebEngineLoadingInfo.ErrorDomain = QWebEngineLoadingInfo.ErrorDomain.NoErrorDomain

    def url(self):
        return QUrl(self.address)

    def status(self):
        return self.result

    def errorDomain(self):
        return self.domain

    def errorCode(self):
        return 0

    def isErrorPage(self):
        return False


def test_source_association_confirmation_replacement_and_transaction_failure(
    workspace, monkeypatch, caplog
):
    panel = workspace.sources["megaopex"]
    item_id = UUID(int=1)
    original = "https://example.invalid/dal?id=42&name=Authentification#decision"
    replacement = "https://example.invalid/dal?key=synthetic-private-value"
    panel.select_item(item_id, None)

    def navigate(value):
        panel.address.setText(value)
        panel.open_address()
        panel.loading_changed(
            panel.page, LoadEvent(value, QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus)
        )

    navigate(original)
    assert panel.associate.isEnabled()
    panel.associate_current_page()
    assert panel.message.text() == "Associé"
    assert workspace.references.references(item_id) == (original, None)

    navigate(replacement)
    assert "Page différente" in panel.message.text()
    assert panel.return_to_reference.isEnabled()
    confirmations = []

    def refuse(title, message, action):
        confirmations.append(message)
        return False

    monkeypatch.setattr(panel, "_confirm", refuse)
    panel.associate_current_page()
    assert "uniquement sur ce poste" in confirmations[0]
    assert replacement not in confirmations[0]
    assert workspace.references.references(item_id) == (original, None)

    monkeypatch.setattr(panel, "_confirm", lambda *_: True)
    with closing(sqlite3.connect(workspace.references.path)) as db:
        db.execute("BEGIN IMMEDIATE")
        panel.associate_current_page()
        assert panel.message.text().startswith("Erreur de sauvegarde")
        assert workspace.references.references(item_id) == (original, None)
        assert panel.associate.isEnabled()
    panel.associate_current_page()
    assert panel.message.text() == "Associé"
    assert workspace.references.references(item_id) == (replacement, None)

    navigate("https://example.invalid/login.action?access_token=synthetic-secret")
    panel.associate_current_page()
    assert panel.message.text().startswith("Association refusée")
    assert "synthetic-secret" not in panel.message.text()
    assert "synthetic-private-value" not in caplog.text
    assert workspace.references.references(item_id) == (replacement, None)
    panel.return_to_reference.trigger()
    assert panel.message.text() == "Restauration en cours…"
    assert panel.view.url() == QUrl(replacement)


def test_stale_load_frontier_and_failed_restoration_preserve_references(workspace):
    panel = workspace.sources["confluence"]
    first, second = UUID(int=1), UUID(int=2)
    a = "https://example.invalid/dal/a"
    b = "https://example.invalid/dal/b?key=business#section"
    workspace.references.save_reference("confluence", first, a, "A")
    workspace.references.save_reference("confluence", second, b, "B", confirmed=True)
    panel.select_item(first, a)
    retired = panel.page
    panel.select_item(second, b)
    panel.loading_changed(
        retired, LoadEvent(a, QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus)
    )
    panel.navigation_blocked(retired)
    assert panel.item_id == second
    assert panel.message.text() == "Restauration en cours…"
    assert not panel.associate.isEnabled()

    panel.loading_changed(
        panel.page,
        LoadEvent(
            b,
            QWebEngineLoadingInfo.LoadStatus.LoadFailedStatus,
            QWebEngineLoadingInfo.ErrorDomain.DnsErrorDomain,
        ),
    )
    assert "connexion réseau" in panel.message.text()
    assert workspace.references.references(first) == (None, a)
    assert workspace.references.references(second) == (None, b)
    panel.return_to_reference.trigger()
    assert panel.message.text() == "Restauration en cours…"

    panel.page.setUrl(QUrl("https://example.invalid/login.action"))
    panel.loading_changed(
        panel.page, LoadEvent(b, QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus)
    )
    assert "reconnectez-vous" in panel.message.text()
    assert workspace.references.references(second) == (None, b)
    panel.return_to_reference.trigger()
    panel.loading_changed(
        panel.page, LoadEvent(b, QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus)
    )
    assert panel.message.text() == "Associé"
    assert not panel.associate.isEnabled()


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
    confluence = "https://example.invalid/wiki/dal?key=product#details"
    references.save_reference("confluence", item.item_id, confluence, "DAL", confirmed=True)
    references.save_source_origins("confluence", {("sso.example.invalid", 443)})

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
    assert window.sources["confluence"].address.text() == confluence
    assert ("sso.example.invalid", 443) in window.sources["confluence"].page.policy.allowed
    assert ("sso.example.invalid", 443) not in window.sources["megaopex"].page.policy.allowed
    assert window.reader.text.toPlainText() == "DAL synthétique"
    for source_panel in window.sources.values():
        source_panel.view.stop()
    window.destroy()
    from shiboken6 import delete

    delete(window)
    delete(owner)


def test_rapid_campaign_navigation_keeps_document_and_references_together(
    workspace, qtbot, tmp_path
):
    campaigns = workspace.campaigns
    product = campaigns.create_product("Produit synthétique")
    version = campaigns.create_version(product.product_id, "v1")
    campaign = campaigns.create_campaign(version.version_id, "Campagne A")
    second_version = campaigns.create_version(product.product_id, "v2")
    other_campaign = campaigns.create_campaign(second_version.version_id, "Campagne B")
    a = synthetic_docx(tmp_path / "DAL-A.docx")
    b = synthetic_docx(tmp_path / "DAL-B.docx", "<w:p><w:r><w:t>Document B</w:t></w:r></w:p>")
    first, second = campaigns.import_documents(campaign.campaign_id, [a, b])
    other = campaigns.import_documents(other_campaign.campaign_id, [a])[0]
    for item, name in ((first, "a"), (second, "b"), (other, "other")):
        for kind in ("megaopex", "confluence"):
            workspace.references.save_reference(
                kind, item.item_id, f"https://example.invalid/{kind}/{name}", name
            )

    def assert_active(item, path, name):
        qtbot.waitUntil(
            lambda: workspace.current_id == item.item_id
            and workspace.document.job is None
            and not workspace.document.preview_pending,
            timeout=70_000,
        )
        assert workspace.document.current_path == path
        for kind, panel in workspace.sources.items():
            assert panel.item_id == item.item_id
            assert panel.reference == f"https://example.invalid/{kind}/{name}"

    workspace.home.open_item.emit(first.item_id)
    workspace.next_button.click()
    assert_active(second, b, "b")
    workspace.previous_button.click()
    assert_active(first, a, "a")
    workspace.finish_button.click()
    assert_active(second, b, "b")
    workspace.open_next_todo()
    assert_active(second, b, "b")
    workspace.show_home()
    workspace.home.open_item.emit(other.item_id)
    assert_active(other, a, "other")
    workspace.campaigns.set_status(other.item_id, True)
    workspace.reopen_current()
    assert_active(other, a, "other")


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
