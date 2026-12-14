import logging
import sqlite3
import sys
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from uuid import UUID
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QPainter, QPdfWriter
from PySide6.QtTest import QSignalSpy
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEnginePage, QWebEngineUrlRequestInfo
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QToolButton,
)
from shiboken6 import delete

from document_reviewer import __main__ as desktop_entry
from document_reviewer.design_system import install
from document_reviewer.review_campaign.adapters import LocalDocumentInspector, SQLiteCampaignStore
from document_reviewer.review_campaign.application import CampaignService
from document_reviewer.review_findings.adapters.sqlite_store import SQLiteFindingStore
from document_reviewer.review_findings.application import ReviewFindings
from document_reviewer.review_layout import ReviewArrangement
from document_reviewer.review_workspace.adapters import (
    SQLiteReferenceCatalog,
    WordComConverter,
    read_docx_preview,
)
from document_reviewer.review_workspace.browser import Interceptor, SourcePage, create_browser
from document_reviewer.review_workspace.document_ui import DocumentPanel
from document_reviewer.review_workspace.docx_ui import DocxPreview, preview_resource_allowed
from document_reviewer.review_workspace.navigation import origin
from document_reviewer.review_workspace.pdf_ui import QtDocumentReader
from document_reviewer.review_workspace.source_access_ui import SourceAccessDialog, site_address
from document_reviewer.review_workspace.source_ui import SourcePanel
from document_reviewer.review_workspace.word_native_ui import NativeWordPane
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


@pytest.fixture(scope="module", autouse=True)
def desktop_style(qapp):
    install(qapp)


@contextmanager
def open_workspace(database, *, with_findings=False):
    owner = QObject()
    findings = None
    if with_findings:
        store = SQLiteFindingStore(database)
        findings = ReviewFindings(store, store, lambda: datetime.now(UTC))
    window = Workspace(owner, database, findings)
    try:
        yield window
    finally:
        window.megaopex.view.stop()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        window.close()
        window.destroy()
        # Qt requires a profile to outlive its pages.
        delete(window)
        delete(owner)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(NativeWordPane, "start", lambda self, prepare: None)
    with open_workspace(tmp_path / "reviews.sqlite3") as window:
        yield window


def test_technical_diagnostics_are_only_in_the_global_help_menu(workspace, tmp_path, monkeypatch):
    exports = []
    monkeypatch.setattr(
        desktop_entry,
        "save_diagnostics",
        lambda window, directory: exports.append((window, directory)),
    )
    desktop_entry.add_desktop_help(workspace, tmp_path)
    workspace.show()

    buttons = workspace.statusBar().findChildren(QPushButton)
    assert [button.text() for button in buttons] == ["Aide"]
    menu = buttons[0].menu()
    assert menu is not None
    action, trace = menu.actions()
    assert trace.text() == "Exporter le journal des exceptions Python…"
    assert action.text() == "Exporter les diagnostics techniques…"
    assert not exports
    action.trigger()
    assert exports == [(workspace, tmp_path)]


def test_help_creates_the_shortcut_only_when_selected(workspace, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        desktop_entry, "save_desktop_shortcut", lambda window, root: calls.append((window, root))
    )
    desktop_entry.add_desktop_help(workspace, None, tmp_path)
    assert not calls
    (help_button,) = workspace.statusBar().findChildren(QPushButton)
    menu = help_button.menu()
    assert menu is not None
    (shortcut,) = menu.actions()
    assert shortcut.text() == "Créer un raccourci sur le Bureau"
    shortcut.trigger()
    assert calls == [(workspace, tmp_path)]


def test_minimize_restore_does_not_close_or_change_documents(workspace, caplog, qtbot):
    workspace.show()
    document = workspace.document
    megaopex_page = workspace.megaopex.page
    confluence = workspace.confluence
    link = "https://example.invalid/wiki/dal"
    confluence.select_version_item(UUID(int=1), link, None)
    with caplog.at_level(logging.INFO, logger="document_reviewer.diagnostics"):
        workspace.showMinimized()
        qtbot.waitUntil(workspace.isMinimized)
        workspace.showNormal()
        qtbot.waitUntil(lambda: workspace.isVisible() and not workspace.isMinimized())
    messages = [r.getMessage() for r in caplog.records if r.name == "document_reviewer.diagnostics"]
    assert [line for line in messages if line.startswith("window_")] == [
        "window_minimized word=inactive",
        "window_restored word=inactive",
    ]
    assert workspace.document is document
    assert workspace.megaopex.page is megaopex_page
    assert workspace.confluence is confluence and confluence.reference == link


@pytest.mark.parametrize("detachable", [True, False])
def test_minimize_state_protects_the_embedded_window(workspace, qtbot, monkeypatch, detachable):
    workspace.show()
    attached = True
    calls: list[bool] = []

    def detach(*, for_minimize=False):
        nonlocal attached
        calls.append(for_minimize)
        attached = not detachable
        return detachable

    monkeypatch.setattr(workspace.document, "attached", lambda: attached)
    monkeypatch.setattr(workspace.document, "detach", detach)
    try:
        workspace.showMinimized()
        qtbot.waitUntil(lambda: bool(calls) and workspace.isMinimized() == detachable)
        assert calls == [True]
        assert workspace.isVisible()
        if not detachable:
            assert "Réduction annulée" in workspace.message.text()
    finally:
        attached = False
        workspace.showNormal()


@pytest.mark.skipif(sys.platform != "win32", reason="Native Windows caption command")
@pytest.mark.parametrize("detachable", [True, False])
def test_windows_caption_detaches_before_minimizing(workspace, qtbot, monkeypatch, detachable):
    import win32con
    import win32gui

    workspace.show()
    qtbot.waitUntil(workspace.isVisible)
    attached = True
    states: list[tuple[bool, bool]] = []

    def detach(*, for_minimize=False):
        nonlocal attached
        states.append((for_minimize, workspace.isMinimized()))
        attached = not detachable
        return detachable

    monkeypatch.setattr(workspace.document, "attached", lambda: attached)
    monkeypatch.setattr(workspace.document, "detach", detach)
    try:
        win32gui.PostMessage(
            int(workspace.winId()), win32con.WM_SYSCOMMAND, win32con.SC_MINIMIZE, 0
        )
        qtbot.waitUntil(lambda: bool(states) and workspace.isMinimized() == detachable)
        assert states == [(True, False)]
        assert workspace.isVisible()
    finally:
        attached = False
        workspace.showNormal()


def test_native_splitters_and_profiles(workspace):
    assert [split.count() for split in workspace.findChildren(QSplitter)] == [2, 2]
    pages = [view.page() for view in workspace.findChildren(QWebEngineView)]
    (first,) = pages
    assert isinstance(workspace.document, NativeWordPane)
    assert not workspace.document.findChildren(QTabWidget)
    assert isinstance(first, SourcePage)
    assert first.profile().isOffTheRecord()
    second_view, second, _ = create_browser(workspace)
    assert second.profile().isOffTheRecord()
    assert first.profile() is not second.profile()
    first.policy.add({("example.invalid", 443)})
    navigation = QWebEnginePage.NavigationType.NavigationTypeRedirect
    assert first.acceptNavigationRequest(QUrl("https://example.invalid/path"), navigation, True)
    assert not second.acceptNavigationRequest(
        QUrl("https://example.invalid/path"), navigation, True
    )
    second_view.deleteLater()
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

    monkeypatch.setattr(panel, "_confirm", lambda *_: True)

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
    panel = workspace.sources["megaopex"]
    first, second = UUID(int=1), UUID(int=2)
    a = "https://example.invalid/dal/a"
    b = "https://example.invalid/dal/b?key=business#section"
    workspace.references.save_reference("megaopex", first, a, "A")
    workspace.references.save_reference("megaopex", second, b, "B", confirmed=True)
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
    assert workspace.references.references(first) == (a, None)
    assert workspace.references.references(second) == (b, None)
    panel.return_to_reference.trigger()
    assert panel.message.text() == "Restauration en cours…"

    panel.page.setUrl(QUrl("https://example.invalid/login.action"))
    panel.loading_changed(
        panel.page, LoadEvent(b, QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus)
    )
    assert "reconnectez-vous" in panel.message.text()
    assert workspace.references.references(second) == (b, None)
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


@pytest.fixture
def passive_document(qtbot):
    owner = QObject()
    preview = DocxPreview(owner)
    reader = QtDocumentReader(preview)
    panel = DocumentPanel(
        WordComConverter(), read_docx_preview, reader, reader, lambda _: None, lambda: None
    )
    preview.finished.connect(panel.preview_finished)
    yield panel
    if panel.job is not None:
        panel.job.wait()
    delete(panel)
    delete(owner)


def test_preview_profile_refuses_external_resources(passive_document):
    page = passive_document.reader.preview.view.page()
    assert page.profile().isOffTheRecord()
    assert not preview_resource_allowed(QUrl("https://example.invalid"))
    assert not preview_resource_allowed(QUrl("file:///private.pdf"))
    assert not preview_resource_allowed(QUrl("review-docx://local/private.pdf"))
    assert not page.acceptNavigationRequest(
        QUrl("https://example.invalid"),
        QWebEnginePage.NavigationType.NavigationTypeLinkClicked,
        True,
    )


def test_reader_repositions_and_selects_text(passive_document, qtbot, tmp_path):
    panel = passive_document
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


def test_workspace_restarts_on_dal_list(qtbot, tmp_path, monkeypatch):
    database = tmp_path / "reviews.sqlite3"

    class NoReferences:
        def references(self, item_id):
            return None, None

    service = CampaignService(
        SQLiteCampaignStore(database), NoReferences(), LocalDocumentInspector()
    )
    product = service.create_product("Produit synthétique")
    version = service.create_version(product.product_id, "2.0")
    service.create_campaign(version.version_id, "Autre campagne")
    campaign = service.create_campaign(version.version_id, "Reprise après fermeture")
    field = '<w:fldSimple w:instr="AUTHOR"/>'
    source = synthetic_docx(tmp_path / "dal-synthetique.docx", field)
    item = service.import_documents(campaign.campaign_id, [source])[0]
    in_progress = service.item_opened(item.item_id)
    service.save_selection(campaign.campaign_id, item.item_id)
    references = SQLiteReferenceCatalog(database)
    references.save_reference(
        "megaopex", item.item_id, "https://example.invalid/catalogue/dal", "DAL"
    )
    confluence = "https://example.invalid/wiki/dal?key=product#details"
    references.save_reference("confluence", item.item_id, confluence, "DAL", confirmed=True)
    references.save_source_origins("confluence", {("sso.example.invalid", 443)})

    opened = []

    def open_word(pane, path):
        assert pane.isVisible()
        opened.append(path)

    monkeypatch.setattr(NativeWordPane, "start", open_word)
    with open_workspace(database) as window:
        window.show()
        qtbot.wait(25)  # Drain queued startup actions, including zero-delay timers.
        assert not opened
        assert window.stack.currentIndex() == 0
        assert window.current_id is None
        assert window.home.current_campaign == campaign.campaign_id
        assert window.campaigns.last_selection() == (campaign.campaign_id, item.item_id)
        assert window.campaigns.get_item(item.item_id).status == in_progress.status
        assert window.home.open_button.isEnabled()
        window.home.open_button.click()
        qtbot.waitUntil(lambda: bool(opened))
        assert window.current_id == item.item_id
        assert window.stack.currentIndex() == 1
        assert window.current_selection is not None
        assert window.current_selection.revision_id == item.revision.revision_id
        assert window.navigation_label.text() == item.name
        assert "Reprise après fermeture" in window.review_context.text()
        assert window.sources["megaopex"].address.text() == "https://example.invalid/catalogue/dal"
        assert window.confluence.reference == confluence
        assert window.references.source_access("confluence")[1] == {("sso.example.invalid", 443)}
        assert ("sso.example.invalid", 443) not in window.sources["megaopex"].page.policy.allowed
        assert opened == [source.resolve()]
        assert not (tmp_path / "word-review-copies").exists()
        assert opened[0].read_bytes() == source.read_bytes()
        synthetic_docx(
            source,
            '<w:p><w:commentRangeStart w:id="7"/><w:r><w:t>Edited DAL</w:t></w:r>'
            '<w:commentRangeEnd w:id="7"/></w:p>',
        )
        with ZipFile(source, "a") as archive:
            archive.writestr(
                "word/comments.xml",
                '<w:comments xmlns:w="http://schemas.openxmlformats.org/'
                'wordprocessingml/2006/main">'
                '<w:comment w:id="7" w:author="Alice" w:date="2026-12-04T08:00:00Z">'
                "<w:p><w:r><w:t>Commentaire synthétique</w:t></w:r></w:p>"
                "</w:comment></w:comments>",
            )
        window.document.released.emit()
        assert window.current_selection.revision_id != item.revision.revision_id
        updated = window.campaigns.get_item(item.item_id)
        assert window.current_selection.revision_id == updated.revision.revision_id
        findings = window._saved_word_findings(item.campaign_id, item.dal_id)
        assert len(findings) == 1
        assert findings[0].text == "Commentaire synthétique"
        assert findings[0].revision_id == window.current_selection.revision_id
        window.megaopex.view.stop()


def test_refresh_remark_reads_latest_saved_revision_without_closing_word(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(NativeWordPane, "start", lambda _pane, path: opened.append(path))
    with open_workspace(tmp_path / "reviews.sqlite3", with_findings=True) as window:
        service = window.campaigns
        product = service.create_product("Produit synthétique")
        version = service.create_version(product.product_id, "v1")
        campaign = service.create_campaign(version.version_id, "Campagne")
        source = synthetic_docx(tmp_path / "synthetic.docx")
        item = service.import_documents(campaign.campaign_id, [source])[0]
        window.open_item(item.item_id)
        panel = window.findings_panel
        assert panel is not None
        assert not panel.findings
        synthetic_docx(
            source,
            '<w:p><w:commentRangeStart w:id="7"/><w:r><w:t>Passage</w:t></w:r>'
            '<w:commentRangeEnd w:id="7"/></w:p>',
        )
        with ZipFile(source, "a") as archive:
            archive.writestr(
                "word/comments.xml",
                '<w:comments xmlns:w="http://schemas.openxmlformats.org/'
                'wordprocessingml/2006/main">'
                '<w:comment w:id="7" w:author="Alice">'
                "<w:p><w:r><w:t>Nouvelle remarque</w:t></w:r></w:p>"
                "</w:comment></w:comments>",
            )
        saved = source.read_bytes()
        panel.refresh_word_comments()
        selection = window.current_selection
        assert selection is not None
        assert selection.revision_id != item.revision.revision_id
        assert len(panel.findings) == 1
        assert panel.findings[0].revision_id == selection.revision_id
        assert panel.findings[0].text == "Nouvelle remarque"
        assert opened == [source]
        assert window.word_job is None
        assert source.read_bytes() == saved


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
        "document_reviewer/review_layout.py",
        "document_reviewer/workspace_preferences.py",
        "document_reviewer/review_workspace/source_access_ui.py",
        "document_reviewer/preview_assets/preview.js",
    } <= names
    assert all(name.startswith("document_reviewer/") or "/" not in name for name in names)
    assert not any(name.endswith(".ini") for name in names)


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


def test_document_load_error_is_visible(passive_document, qtbot, tmp_path):
    panel = passive_document
    panel.load(tmp_path / "missing.pdf", False)
    qtbot.waitUntil(lambda: panel.job is None)
    assert panel.message.property("state") == "error"
    assert panel.open_button.isEnabled()


def test_rich_docx_with_field_and_table(passive_document, qtbot, tmp_path):
    panel = passive_document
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


@pytest.mark.parametrize(
    ("arrangement", "visible"),
    [
        (ReviewArrangement.TRIPTYCH, {"document", "megaopex", "confluence"}),
        (ReviewArrangement.DOCUMENT, {"document", "megaopex", "confluence"}),
        (ReviewArrangement.MEGAOPEX, {"document", "megaopex"}),
        (ReviewArrangement.CONFLUENCE, {"document", "confluence"}),
    ],
)
def test_arrangement_and_maximize_keep_live_views(workspace, qtbot, arrangement, visible):
    workspace.stack.setCurrentIndex(1)
    workspace.show()
    workspace.activateWindow()
    layout = workspace.review_layout
    views = {"megaopex": workspace.megaopex.view}
    pages = {name: view.page() for name, view in views.items()}
    profiles = {name: page.profile() for name, page in pages.items()}
    for view in views.values():
        with qtbot.waitSignal(view.loadFinished, timeout=10000):
            view.setUrl(QUrl("about:blank"))
    for view in views.values():
        view.setZoomFactor(1.3)
    item = UUID(int=1)
    workspace.current_id = item

    qtbot.waitUntil(workspace.isActiveWindow)
    load_spies = {name: QSignalSpy(view.loadStarted) for name, view in views.items()}
    url_spies = {name: QSignalSpy(view.urlChanged) for name, view in views.items()}
    workspace.arrangement_actions[arrangement].trigger()
    assert layout.arrangement == arrangement
    assert workspace.arrangement_picker.currentData() == arrangement.value
    assert {key for key, panel in layout.panels.items() if panel.isVisible()} == visible
    actions = {"document": workspace.document.maximize_action}
    actions.update({key: panel.maximize_action for key, panel in workspace.sources.items()})
    for key in visible:
        actions[key].trigger()
        assert {k for k, panel in layout.panels.items() if panel.isVisible()} == {key}
        assert actions[key].text() == "Restaurer la disposition"
        if key == "document":
            qtbot.keyClick(workspace, Qt.Key.Key_Escape)
        else:
            actions[key].trigger()
        assert layout.maximized is None
        assert {k for k, panel in layout.panels.items() if panel.isVisible()} == visible

    qtbot.wait(80)
    for name, view in views.items():
        assert view.page() is pages[name]
        assert view.page().profile() is profiles[name]
        assert view.zoomFactor() == 1.3
        assert load_spies[name].count() == 0, f"{name}: navigation started"
        assert url_spies[name].count() == 0, f"{name}: URL changed"
    assert workspace.current_id == item


def test_preference_restart_and_reset_keep_source_approvals(tmp_path, qtbot, monkeypatch):
    database = tmp_path / "synthetic.sqlite3"
    address = "https://sso.example.invalid:444"
    main = "https://reference.example.invalid"
    with open_workspace(database) as workspace:
        workspace.stack.setCurrentIndex(1)
        workspace.show()
        horizontal = workspace.review_layout.horizontal
        vertical = workspace.review_layout.vertical
        qtbot.keyClick(horizontal.handle(1), Qt.Key.Key_Right)
        qtbot.keyClick(vertical.handle(1), Qt.Key.Key_Down)
        ratios = tuple(
            workspace.preferences.text(f"display/{key}") for key in ("horizontal", "vertical")
        )
        assert all(ratios)
        workspace.arrangement_actions[ReviewArrangement.MEGAOPEX].trigger()
        workspace.compact_action.trigger()
        workspace.sources["megaopex"].set_zoom(130)
        source = workspace.sources["megaopex"]
        advanced = SourceAccessDialog(source.source_name, "", set(), source._update_access, source)
        advanced.primary.setText(main + "/page")
        advanced.approve.click()
        assert advanced.error.property("state") == "error"
        assert not source.view.page().policy.permits(QUrl(main))
        advanced.primary.setText(main)
        advanced.approve.click()
        assert source.view.page().policy.permits(QUrl(main))
        source.report_blocked_site(address)
        monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
        source.review_blocked.trigger()
        workspace.document.maximize_action.trigger()

    with open_workspace(database) as workspace:
        workspace.stack.setCurrentIndex(1)
        workspace.show()
        assert workspace.review_layout.arrangement == ReviewArrangement.MEGAOPEX
        assert workspace.review_layout.maximized is None
        assert (
            tuple(
                workspace.preferences.text(f"display/{key}") for key in ("horizontal", "vertical")
            )
            == ratios
        )
        assert workspace.toolbar.compact
        assert workspace.document.toolbar.compact
        first = workspace.sources["megaopex"]
        assert first.view.zoomFactor() == 1.3
        assert first.view.page().policy.permits(QUrl(address + "/login"))
        assert first.view.page().policy.permits(QUrl(main))
        workspace.reset_display()
        assert not workspace.toolbar.compact
        assert workspace.review_layout.arrangement == ReviewArrangement.TRIPTYCH
        assert first.view.zoomFactor() == 1.0
        assert first.view.page().policy.permits(QUrl(address))
        assert not workspace.preferences.text("display/horizontal")


@pytest.mark.parametrize(
    "address",
    [
        "https://user@example.invalid",
        "https://example.invalid/page",
        "https://example.invalid?token=synthetic",
        "https://example.invalid#fragment",
        "http://example.invalid",
        "https://example.invalid:0",
    ],
)
def test_advanced_access_only_accepts_https_site_addresses(address):
    with pytest.raises(ValueError):
        site_address(address)


def test_blocked_requests_expose_only_origin_and_wait_for_approval(workspace, monkeypatch):
    source = workspace.sources["megaopex"]
    page = source.view.page()
    site = "https://sso.example.invalid"
    url = QUrl(site + "/login?token=synthetic")
    local = QUrl("file:///synthetic")
    nav = QWebEnginePage.NavigationType.NavigationTypeRedirect
    original = QSignalSpy(page.origin_blocked)
    assert not page.acceptNavigationRequest(url, nav, True)
    assert not page.acceptNavigationRequest(local, nav, True)
    assert original.count() == 1
    assert original.at(0) == [site]
    assert source.review_blocked.isVisible()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    source.review_blocked.trigger()
    assert not page.policy.permits(url)
    assert workspace.references.source_access("megaopex") == (None, set())
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    source.review_blocked.trigger()
    assert page.acceptNavigationRequest(url, nav, True)
    assert workspace.references.source_access("megaopex") == (None, {("sso.example.invalid", 443)})
    assert not source.review_blocked.isVisible()
    assert not page.policy.permits(QUrl("https://sso.example.invalid:444"))

    class Resource:
        def requestUrl(self):
            return QUrl("https://resources.example.invalid/file?secret=synthetic")

        def resourceType(self):
            return QWebEngineUrlRequestInfo.ResourceType.ResourceTypeImage

        def block(self, value):
            self.blocked = value

    interceptor = Interceptor(page.policy, source)
    spy = QSignalSpy(page.policy.origin_blocked)
    resource = Resource()
    interceptor.interceptRequest(resource)
    interceptor.interceptRequest(resource)
    assert resource.blocked
    assert spy.count() == 1
    assert spy.at(0) == ["https://resources.example.invalid"]


def test_toolbar_keyboard_overflow_and_document_option(workspace, qtbot):
    workspace.stack.setCurrentIndex(1)
    workspace.show()
    workspace.activateWindow()
    bar = workspace.sources["megaopex"].toolbar
    assert not workspace.sources["megaopex"].address.isVisible()
    address_button = next(
        button
        for button in bar.findChildren(QToolButton)
        if button.accessibleName() == "Afficher ou modifier l’adresse"
    )
    assert address_button.isVisible()
    workspace.resize(640, 640)
    qtbot.waitUntil(
        lambda: any(action.text() == "Réinitialiser le zoom" for action in bar.menu.actions())
    )
    workspace.compact_action.trigger()
    assert not address_button.isVisible()
    assert bar.more.focusPolicy() == Qt.FocusPolicy.StrongFocus
    bar.more.setFocus()
    menu_seen = []

    def dismiss_menu():
        menu_seen.append(bar.menu.isVisible())
        qtbot.keyClick(bar.menu, Qt.Key.Key_Escape)

    QTimer.singleShot(0, dismiss_menu)
    qtbot.keyClick(bar.more, Qt.Key.Key_Space)
    qtbot.waitUntil(lambda: bool(menu_seen))
    assert menu_seen == [True]
    assert not bar.menu.isVisible()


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
        assert workspace.current_id == item.item_id
        assert workspace.current_selection is not None
        assert workspace.current_selection.revision_id == item.revision.revision_id
        assert Path(workspace.campaigns.get_item(item.item_id).source_path) == path
        for kind, panel in workspace.sources.items():
            assert panel.item_id == item.item_id
            assert panel.reference == f"https://example.invalid/{kind}/{name}"

    workspace.home.open_item.emit(first.item_id)
    workspace.next_button.trigger()
    assert_active(second, b, "b")
    workspace.previous_button.trigger()
    assert_active(first, a, "a")
    workspace.finish_button.trigger()
    assert_active(second, b, "b")
    workspace.open_next_todo()
    assert_active(second, b, "b")
    workspace.show_home()
    workspace.home.open_item.emit(other.item_id)
    assert_active(other, a, "other")
    workspace.campaigns.set_status(other.item_id, True)
    workspace.reopen_current()
    assert_active(other, a, "other")


def test_source_empty_state_does_not_replace_browser(workspace):
    panel = workspace.sources["megaopex"]
    page_before = panel.view.page()
    panel.select_item(UUID(int=1), None)
    selected_page = panel.view.page()
    assert selected_page is not page_before
    assert not panel.empty_state.isHidden()
    assert panel.view.isHidden()
    assert panel.open_source.text() == "Ouvrir MegaOPEX…"
    panel.clear_item()
    assert panel.empty_state.isHidden()
    assert not panel.view.isHidden()


def test_renderer_failure_isolated_and_explicit_recovery(workspace):
    panel = workspace.megaopex
    other = workspace.confluence
    item = UUID(int=1)
    address = "https://example.invalid/dal/one"
    workspace.references.save_reference("megaopex", item, address, "A")
    panel.select_item(item, address)
    old = panel.page
    profile = old.profile()
    other.select_version_item(item, "https://example.invalid/wiki", None)
    reason = QWebEnginePage.RenderProcessTerminationStatus.CrashedTerminationStatus
    old.renderProcessTerminated.emit(reason, 1)
    assert panel.renderer_failed
    assert panel.message.property("state") == "error"
    assert not panel.associate.isEnabled()
    assert other.reference == "https://example.invalid/wiki"
    assert workspace.references.references(item) == (address, None)
    panel.reload_action.trigger()
    assert panel.page is not old
    assert panel.page.profile() is profile
    assert panel.pending_restore == QUrl(address)
    panel.renderer_terminated(old, reason, 1)
    assert not panel.renderer_failed
    assert workspace.references.references(item) == (address, None)


def native_save_fixture(workspace, monkeypatch, source):
    from document_reviewer.review_workspace import word_native_ui
    from document_reviewer.review_workspace.word_lifecycle import WordSaveCloseResult

    target = word_native_ui.DetachedWord(source, 42, (7, 9))
    opened = [target]
    calls = []
    can_save = [True]

    def save_and_close(path, handle, owner):
        calls.append((path, handle, owner))
        if not can_save[0]:
            return WordSaveCloseResult(False, "Word a refusé l’enregistrement.")
        return WordSaveCloseResult(True)

    def verify_closed(marker):
        assert marker == target
        opened.clear()
        return True

    monkeypatch.setattr(workspace.document, "save_close_target", lambda: next(iter(opened), None))
    monkeypatch.setattr(workspace.document, "confirm_saved_close", verify_closed)
    monkeypatch.setattr(workspace.document, "visible_word_open", lambda: False)
    monkeypatch.setattr(word_native_ui, "save_and_close_word", save_and_close)
    return can_save, calls


def import_review_pair(workspace, tmp_path):
    service = workspace.campaigns
    product = service.create_product("Produit synthétique")
    version = service.create_version(product.product_id, "v1")
    campaign = service.create_campaign(version.version_id, "Campagne synthétique")
    source = synthetic_docx(tmp_path / "DAL-A.docx")
    following = synthetic_docx(
        tmp_path / "DAL-B.docx", "<w:p><w:r><w:t>Second DAL</w:t></w:r></w:p>"
    )
    first, second = service.import_documents(campaign.campaign_id, [source, following])
    workspace.open_item(first.item_id)
    return source, first, second


def test_finish_requires_save_success_and_opens_next_once(workspace, qtbot, monkeypatch, tmp_path):
    from document_reviewer.review_campaign.api import ReviewStatus

    source, first, second = import_review_pair(workspace, tmp_path)
    can_save, calls = native_save_fixture(workspace, monkeypatch, source)
    can_save[0] = False

    workspace.finish_button.trigger()
    assert "Enregistrement" in workspace.finish_feedback.text()
    assert not workspace.finish_button.isEnabled()
    assert workspace.operation_cover.isVisible()
    workspace.finish_and_next()  # Double click never starts another save.
    qtbot.waitUntil(lambda: workspace.word_job is None)
    assert len(calls) == 1
    assert not workspace.operation_cover.isVisible()
    assert "refusé" in workspace.finish_feedback.text()
    assert workspace.current_id == first.item_id
    assert workspace.campaigns.get_item(first.item_id).status == ReviewStatus.IN_PROGRESS

    synthetic_docx(source, "<w:p><w:r><w:t>Dernière version enregistrée</w:t></w:r></w:p>")
    can_save[0] = True
    confirmed = workspace.document.confirm_saved_close
    attempts = []

    def delayed_release(target):
        assert workspace.operation_cover.isVisible()
        attempts.append(workspace.current_id)
        return len(attempts) >= 2 and confirmed(target)

    monkeypatch.setattr(workspace.document, "confirm_saved_close", delayed_release)
    workspace.finish_button.trigger()
    qtbot.waitUntil(lambda: workspace.word_job is None)
    assert attempts == [first.item_id, first.item_id]
    assert not workspace.operation_cover.isVisible()
    finished = workspace.campaigns.get_item(first.item_id)
    assert calls == [(source, 42, (7, 9))] * 2
    assert finished.status == ReviewStatus.DONE
    assert finished.revision.revision_id != first.revision.revision_id
    assert workspace.current_id == second.item_id


def test_back_saves_word_without_marking_the_item_done(workspace, qtbot, monkeypatch, tmp_path):
    from document_reviewer.review_campaign.api import ReviewStatus

    source, first, _second = import_review_pair(workspace, tmp_path)
    _can_save, calls = native_save_fixture(workspace, monkeypatch, source)
    workspace.back_button.trigger()
    qtbot.waitUntil(lambda: workspace.word_job is None)
    assert calls == [(source, 42, (7, 9))]
    assert workspace.stack.currentIndex() == 0
    assert workspace.current_id is None
    assert workspace.campaigns.get_item(first.item_id).status == ReviewStatus.IN_PROGRESS


def test_back_cover_remains_animated_and_visible_until_the_home_page(
    workspace, qtbot, monkeypatch, tmp_path
):
    from document_reviewer.review_workspace import word_native_ui

    source, first, _second = import_review_pair(workspace, tmp_path)
    native_save_fixture(workspace, monkeypatch, source)
    save = word_native_ui.save_and_close_word
    permit_save = Event()
    frames = []
    transitions = []

    def delayed_save(*args):
        if not permit_save.wait(5):
            raise TimeoutError("Synthetic Word job did not receive clearance.")
        return save(*args)

    monkeypatch.setattr(word_native_ui, "save_and_close_word", delayed_save)
    workspace.show()
    cover = workspace.operation_cover
    workspace.stack.currentChanged.connect(
        lambda index: transitions.append((index, cover.isVisible()))
    )
    workspace.back_button.trigger()
    try:
        assert QApplication.activeModalWidget() is cover
        assert cover.isVisible() and cover.isWindow()
        assert cover.indicator.isVisible()
        assert cover.indicator.minimum() == cover.indicator.maximum() == 0
        assert workspace.current_id == first.item_id
        qtbot.keyClick(cover, Qt.Key.Key_Escape)
        assert cover.isVisible()
        QTimer.singleShot(0, lambda: frames.append(cover.indicator.isVisible()))
        qtbot.waitUntil(lambda: frames == [True])
    finally:
        permit_save.set()
        qtbot.waitUntil(lambda: workspace.word_job is None)
    assert transitions == [(0, True)]
    assert not cover.isVisible()
    assert QApplication.activeModalWidget() is None


def test_closing_app_waits_for_word_and_aborts_on_refusal(workspace, qtbot, monkeypatch, tmp_path):
    source, _first, _second = import_review_pair(workspace, tmp_path)
    can_save, calls = native_save_fixture(workspace, monkeypatch, source)
    workspace.show()
    can_save[0] = False
    assert not workspace.close()
    qtbot.waitUntil(lambda: workspace.word_job is None)
    assert workspace.isVisible()
    can_save[0] = True
    assert not workspace.close()
    qtbot.waitUntil(lambda: workspace.word_job is None and not workspace.isVisible())
    assert calls == [(source, 42, (7, 9))] * 2


def test_review_source_keeps_address_discreet_and_keyboard_accessible(workspace):
    panel = workspace.megaopex
    bar = panel.toolbar
    bar.set_compact(False)
    bar.resize(620, 38)
    assert bar.property("reviewToolbar") is True
    assert panel.address_dialog.isHidden()
    address_button = next(
        button
        for button in bar.findChildren(QToolButton)
        if button.accessibleName() == "Afficher ou modifier l’adresse"
    )
    assert address_button.text() == ""
    assert not address_button.icon().isNull()
    assert address_button.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert address_button.toolTip() == address_button.accessibleName()
    assert any(action.text() == "Agrandir le zoom" for action in bar.menu.actions())

    panel.select_item(UUID(int=1), None)
    assert panel.toolbar.badge.text() == "À associer"
    assert panel.message.isHidden()
    panel.renderer_failed = True
    panel._show_association()
    assert not panel.message.isHidden()
    assert "Rendu interrompu" in panel.message.text()

    bar.set_compact(True)
    assert address_button.isHidden()
    assert any(action.text() == "Afficher ou modifier l’adresse" for action in bar.menu.actions())


def test_app_icon_is_visible_at_taskbar_sizes_even_after_minimization(workspace, qtbot):
    workspace.show()
    icon = workspace.windowIcon()
    for size in (16, 24, 32, 48):
        image = icon.pixmap(size, size).toImage()
        assert not image.isNull()
        assert (image.width(), image.height()) == (size, size)
        assert image.pixelColor(size // 2, size // 2).alpha() == 255
        assert image.pixelColor(0, 0).alpha() < 255
    workspace.showMinimized()
    qtbot.waitUntil(workspace.isMinimized)
    assert workspace.windowIcon().cacheKey() == icon.cacheKey()
    workspace.showNormal()


def test_local_operation_covers_async_work_and_releases_on_error(workspace, qtbot):
    workspace.show()
    runner = workspace.operations
    cover = workspace.operation_cover
    allow = Event()
    results = []

    def delayed_work():
        if not allow.wait(5):
            raise TimeoutError("Synthetic import timeout")
        return 2

    def completed(count):
        assert not cover.isVisible()
        results.append(count)

    def failed():
        assert not cover.isVisible()
        results.append("failed")

    runner.run("Import synthétique", delayed_work, completed, failed)
    try:
        job = runner.job
        assert job is not None and cover.isVisible()
        runner.run("Demande en double", lambda: 3, completed, failed)
        assert runner.job is job
        assert not workspace.close()
        assert workspace.isVisible()
    finally:
        allow.set()
        qtbot.waitUntil(lambda: runner.job is None)
    assert results == [2]

    def error():
        raise OSError("Synthetic export failure")

    runner.run("Export synthétique", error, completed, failed)
    qtbot.waitUntil(lambda: runner.job is None)
    assert results == [2, "failed"]
    assert workspace.isVisible()
    assert not cover.isVisible()


def test_close_diagnostics_distinguish_separate_word_mode(workspace, tmp_path):
    from document_reviewer.diagnostics import local_diagnostics

    workspace.document.open_separately = True
    workspace.show()
    with local_diagnostics(tmp_path):
        assert workspace.close()
    content = (tmp_path / "diagnostics.log").read_text(encoding="utf-8")
    assert "window_close_requested word=separate_mode source=application" in content
    assert "window_close_accepted word=separate_mode" in content


def test_word_window_mode_is_persisted_separately_from_layout(workspace):
    from document_reviewer.workspace_preferences import WorkspacePreferences

    assert not workspace.document.open_separately
    workspace._set_word_window_mode(True)
    assert workspace.document.open_separately
    assert workspace.preferences.sync()
    settings_path = workspace.preferences.settings.fileName()
    persisted = WorkspacePreferences(Path(settings_path))
    assert persisted.text("word/window") == "separate"
    workspace.reset_display()
    assert persisted.text("word/window") == "separate"
    workspace._set_word_window_mode(False)
    assert not workspace.document.open_separately
    assert WorkspacePreferences(Path(settings_path)).text("word/window") == "embedded"


def test_separate_word_finishes_and_closes_without_mutating_word(workspace, tmp_path, monkeypatch):
    from document_reviewer.review_campaign.api import ReviewStatus
    from document_reviewer.review_workspace import word_native_ui

    source, first, second = import_review_pair(workspace, tmp_path)
    launched: list[str] = []
    monkeypatch.setattr(word_native_ui.os, "startfile", launched.append, raising=False)

    def unexpected_auto_close(*_args):
        raise AssertionError("Separate Word must not be saved or closed by the application")

    monkeypatch.setattr(word_native_ui, "save_and_close_word", unexpected_auto_close)
    monkeypatch.setattr(workspace.document, "start", workspace.document.open_document_separately)
    workspace._set_word_window_mode(True)
    workspace.reopen_word()
    assert launched == [str(source)]
    workspace.finish_and_next()
    assert workspace.campaigns.get_item(first.item_id).status == ReviewStatus.DONE
    assert workspace.current_id == second.item_id
    assert len(launched) == 2
    assert workspace.word_job is None
    assert workspace.close()
    assert workspace.word_job is None


def test_separate_word_layout_uses_references_and_remembers_confluence_only(
    workspace, tmp_path, qtbot, monkeypatch
):
    from document_reviewer.review_workspace import word_native_ui

    workspace.show()
    source, first, second = import_review_pair(workspace, tmp_path)
    layout = workspace.review_layout
    layout.select(ReviewArrangement.MEGAOPEX)
    assert workspace.document.isVisible()
    launched: list[str] = []
    monkeypatch.setattr(word_native_ui.os, "startfile", launched.append, raising=False)

    def start(path):
        if workspace.document.open_separately:
            workspace.document.open_document_separately(path)
        else:
            workspace.document.opened_separately = False

    monkeypatch.setattr(workspace.document, "start", start)
    workspace._set_word_window_mode(True)
    # The checkbox configures the next open, not the current embedded panel.
    assert workspace.document.isVisible()
    workspace.reopen_word()
    assert launched == [str(source)]
    assert not workspace.document.isVisible()
    assert workspace.reopen_separate_word_action in workspace.toolbar.menu.actions()
    assert workspace.arrangement_actions[ReviewArrangement.CONFLUENCE_ONLY] in (
        workspace.toolbar.menu.actions()
    )
    assert workspace.arrangement_actions[ReviewArrangement.DOCUMENT] not in (
        workspace.toolbar.menu.actions()
    )
    assert workspace.arrangement_picker.currentText() == "MegaOPEX et Confluence"
    assert workspace.arrangement_picker.count() == 2
    assert all(panel.isVisible() for panel in workspace.sources.values())
    assert not workspace.document.isAncestorOf(workspace.document.history)

    views = {"megaopex": workspace.megaopex.view}
    for view in views.values():
        with qtbot.waitSignal(view.loadFinished, timeout=10000):
            view.setUrl(QUrl("about:blank"))
    spies = {name: QSignalSpy(view.loadStarted) for name, view in views.items()}
    picker = workspace.arrangement_picker
    picker.setCurrentIndex(picker.findText("Confluence seul"))
    assert not workspace.document.isVisible()
    assert not workspace.sources["megaopex"].isVisible()
    assert workspace.sources["confluence"].isVisible()
    qtbot.wait(80)
    assert all(spy.count() == 0 for spy in spies.values())
    assert workspace.megaopex.view is views["megaopex"]
    assert not workspace.confluence.findChildren(QWebEngineView)

    workspace.open_item(second.item_id)
    assert layout.arrangement == ReviewArrangement.CONFLUENCE_ONLY
    assert len(launched) == 2
    workspace._set_word_window_mode(False)
    workspace.open_item(first.item_id)
    assert layout.arrangement == ReviewArrangement.MEGAOPEX
    assert workspace.document.isVisible()
    assert not workspace.reopen_separate_word_action.isVisible()

    workspace._set_word_window_mode(True)
    workspace.reopen_word()
    assert layout.arrangement == ReviewArrangement.CONFLUENCE_ONLY
    workspace.reset_display()
    assert layout.arrangement == ReviewArrangement.REFERENCES
    assert not workspace.document.isVisible()


def test_separate_word_launch_failure_keeps_word_feedback_visible(workspace, tmp_path, monkeypatch):
    from document_reviewer.review_workspace import word_native_ui

    workspace.show()
    import_review_pair(workspace, tmp_path)
    monkeypatch.setattr(workspace.document, "start", workspace.document.open_document_separately)
    workspace._set_word_window_mode(True)
    monkeypatch.setattr(word_native_ui.os, "startfile", lambda _path: None, raising=False)
    workspace.reopen_word()
    assert not workspace.document.isVisible()

    def fail(_path):
        raise OSError("synthetic launch failure")

    monkeypatch.setattr(word_native_ui.os, "startfile", fail)
    workspace.reopen_word()
    assert workspace.document.isVisible()
    assert workspace.document.reopen_action.isEnabled()


def test_confluence_tabs_follow_product_version_and_keep_dal_association(
    workspace, tmp_path, qtbot, monkeypatch
):
    from uuid import uuid4

    from document_reviewer.review_workspace.api import VersionAdr

    workspace.show()
    _, first, second = import_review_pair(workspace, tmp_path)
    service = workspace.campaigns
    campaign = next(
        entry for entry in service.campaigns() if entry.campaign_id == first.campaign_id
    )
    dal_url = "https://example.invalid/reference"
    workspace.references.save_reference("confluence", first.item_id, dal_url, "DAL")
    a = VersionAdr(uuid4(), "ADR fictif A", "https://example.invalid/decision-a")
    b = VersionAdr(uuid4(), "ADR fictif B", "https://example.invalid/decision-b")
    workspace.references.save_version_adr(campaign.version_id, a)
    workspace.references.save_version_adr(campaign.version_id, b)
    confluence = workspace.confluence
    tabs = confluence.adr_tabs
    opened = []

    def external_open(url):
        opened.append(url.toString())
        return True

    monkeypatch.setattr(confluence, "open_url", external_open)
    assert not confluence.findChildren(QWebEngineView)
    workspace.open_item(first.item_id)
    assert [tabs.tabs.tabText(i) for i in range(3)] == ["Page du DAL", a.label, b.label]
    assert opened == []
    confluence.open_action.trigger()
    assert opened == [dal_url]
    tabs.tabs.setCurrentIndex(2)
    assert opened == [dal_url]
    qtbot.mouseClick(confluence.open_button, Qt.MouseButton.LeftButton)
    assert opened == [dal_url, b.url]
    assert workspace.references.references(first.item_id) == (None, dal_url)

    workspace.open_item(second.item_id)
    assert opened == [dal_url, b.url]
    assert confluence.selected_adr == b
    tabs.tabs.setCurrentIndex(0)
    assert not confluence.open_action.isEnabled()
    workspace.open_item(first.item_id)
    assert confluence.reference == dal_url
    product = service.create_product("Autre produit synthétique")
    version = service.create_version(product.product_id, "v2")
    other_campaign = service.create_campaign(version.version_id, "Autre version")
    (other,) = service.import_documents(
        other_campaign.campaign_id, [synthetic_docx(tmp_path / "autre.docx")]
    )
    workspace.open_item(other.item_id)
    assert tabs.tabs.count() == 1
    assert tabs.tabs.isHidden()
    assert confluence.reference is None
    workspace.show_home()
    assert tabs.isHidden()


def test_version_adr_actions_add_edit_and_remove_without_editing_confluence(
    workspace, tmp_path, qtbot, monkeypatch
):
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit

    workspace.show()
    import_review_pair(workspace, tmp_path)
    panel = workspace.confluence
    tabs = panel.adr_tabs
    monkeypatch.setattr(panel, "open_url", lambda url: pytest.fail("Saving must not open a URL"))
    saved_url = "https://example.invalid/adr?pageId=23"
    callbacks = []

    def edit_dialog(label, url):
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, QDialog)
        dialog.findChild(QLineEdit, "adr-label").setText(label)
        dialog.findChild(QLineEdit, "adr-url").setText(url)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
        callbacks.append(label)

    QTimer.singleShot(0, lambda: edit_dialog("ADR ajouté", saved_url))
    tabs.add.trigger()
    assert callbacks == ["ADR ajouté"]
    assert panel.selected_adr is not None and panel.selected_adr.url == saved_url
    assert tabs.tabs.tabText(tabs.tabs.currentIndex()) == "ADR ajouté"
    QTimer.singleShot(0, lambda: edit_dialog("ADR renommé", saved_url))
    tabs.edit.trigger()
    assert callbacks == ["ADR ajouté", "ADR renommé"]
    assert tabs.tabs.tabText(tabs.tabs.currentIndex()) == "ADR renommé"
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    tabs.remove.trigger()
    assert tabs.tabs.isHidden()
    assert panel.reference is None


def test_confluence_dal_reference_is_saved_without_opening_and_browser_failure_is_reported(
    workspace, monkeypatch
):
    from PySide6.QtWidgets import QInputDialog

    panel = workspace.confluence
    item_id = UUID(int=1)
    panel.select_version_item(item_id, None, None)
    handed = []

    def browser(url):
        handed.append(url.toString())
        return False

    monkeypatch.setattr(panel, "open_url", browser)
    address = "https://example.invalid/wiki/pages?id=42#revision"
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: (address, True))
    panel.associate.trigger()
    assert handed == []
    assert workspace.references.references(item_id) == (None, address)
    panel.open_action.trigger()
    assert handed == [address]
    assert "Impossible d’ouvrir le navigateur" in panel.message.text()

    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("http://example.invalid/wiki", True))
    panel.associate.trigger()
    assert workspace.references.references(item_id) == (None, address)
    panel.select_version_item(item_id, "https://example.invalid/login.action?token=fake", None)
    panel.open_action.trigger()
    assert handed == [address]
    assert panel.message.property("state") == "error"
