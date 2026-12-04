"""Offline DOCX preview in a dedicated, network-denied profile."""

import logging
from base64 import b64encode
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .ports import DocumentError

_SCHEME = b"review-docx"
_INDEX = "review-docx://local/index.html"
_SCRIPT = "review-docx://local/preview.js"
_ASSET = Path(__file__).resolve().parents[1] / "preview_assets" / "preview.js"
_HTML_START = b"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';
script-src 'self'; style-src 'unsafe-inline'; frame-src about: 'self';
img-src data: blob:; font-src data: blob:; base-uri 'none'; form-action 'none'">
<title>dr-loading</title><style>html,body{height:100%;margin:0;background:white}
iframe{display:block;width:100%;height:100%;border:0}</style></head>
<body><div hidden id="docx">"""
_HTML_END = b'</div><script src="/preview.js"></script></body></html>'

# Register before QApplication, including in the GUI tests.
scheme = QWebEngineUrlScheme(_SCHEME)
scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme)
QWebEngineUrlScheme.registerScheme(scheme)


def preview_resource_allowed(url: QUrl) -> bool:
    return url.toString() in {_INDEX, _SCRIPT, "about:blank", "about:srcdoc"} or url.scheme() in {
        "data",
        "blob",
    }


class PreviewInterceptor(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:
        info.block(not preview_resource_allowed(info.requestUrl()))


class PreviewResources(QWebEngineUrlSchemeHandler):
    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.document = b""
        self.script = b""

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:
        url = job.requestUrl().toString()
        if job.requestMethod() != b"GET":
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return
        if url == _INDEX and self.document:
            content = _HTML_START + b64encode(self.document) + _HTML_END
            mime = b"text/html"
        elif url == _SCRIPT and self.script:
            content = self.script
            mime = b"application/javascript"
        else:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        buffer = QBuffer(job)
        buffer.setData(content)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(mime, buffer)


class PreviewPage(QWebEnginePage):
    def __init__(self, profile: QWebEngineProfile, parent: QObject) -> None:
        super().__init__(profile, parent)
        self.console_levels: set[QWebEnginePage.JavaScriptConsoleMessageLevel] = set()
        self.renderProcessTerminated.connect(self.log_renderer_exit)
        self.newWindowRequested.connect(lambda request: None)
        self.permissionRequested.connect(lambda permission: permission.deny())
        self.certificateError.connect(lambda error: error.rejectCertificate())
        self.fileSystemAccessRequested.connect(lambda request: request.reject())
        self.fullScreenRequested.connect(lambda request: request.reject())
        self.selectClientCertificate.connect(lambda selection: selection.selectNone())
        profile.downloadRequested.connect(lambda download: download.cancel())
        settings = self.settings()
        for attribute in (
            QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows,
            QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard,
            QWebEngineSettings.WebAttribute.JavascriptCanPaste,
            QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,
            QWebEngineSettings.WebAttribute.PluginsEnabled,
            QWebEngineSettings.WebAttribute.PdfViewerEnabled,
            QWebEngineSettings.WebAttribute.DnsPrefetchEnabled,
        ):
            settings.setAttribute(attribute, False)
        settings.setUnknownUrlSchemePolicy(
            QWebEngineSettings.UnknownUrlSchemePolicy.DisallowUnknownUrlSchemes
        )

    def log_renderer_exit(
        self, reason: QWebEnginePage.RenderProcessTerminationStatus, code: int
    ) -> None:
        logging.getLogger("document_reviewer.diagnostics").warning(
            "preview_renderer_exit reason=%d code=%d", reason.value, code
        )

    def javaScriptConsoleMessage(
        self,
        level: QWebEnginePage.JavaScriptConsoleMessageLevel,
        message: str,
        lineNumber: int,
        sourceID: str,
    ) -> None:
        if level in self.console_levels:
            return
        self.console_levels.add(level)
        logger = logging.getLogger("document_reviewer.diagnostics")
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.WarningMessageLevel:
            logger.warning("preview_js_warning")
        elif level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            logger.error("preview_js_error")

    def acceptNavigationRequest(
        self, url: QUrl | str, navigation_type: QWebEnginePage.NavigationType, is_main_frame: bool
    ) -> bool:
        address = QUrl(url).toString()
        if is_main_frame:
            return address in {_INDEX, "about:blank"}
        return address in {"about:blank", "about:srcdoc"}

    def chooseFiles(
        self,
        mode: QWebEnginePage.FileSelectionMode,
        old_files: Sequence[str],
        accepted: Sequence[str],
    ) -> list[str]:
        return []


class DocxPreview(QWidget):
    finished = Signal(bool)

    def __init__(self, owner: QObject) -> None:
        super().__init__()
        self.view = QWebEngineView()
        self.view.setAccessibleName("Aperçu Word mis en forme")
        self.view.setAcceptDrops(False)
        profile = QWebEngineProfile(owner)
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
        profile.setUrlRequestInterceptor(PreviewInterceptor(profile))
        self.resources = PreviewResources(profile)
        profile.installUrlSchemeHandler(_SCHEME, self.resources)
        self.view.setPage(PreviewPage(profile, self.view))
        self.pending = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.complete(False))
        self.view.titleChanged.connect(self.title_changed)
        self.view.loadFinished.connect(self.loaded)
        self.view.page().renderProcessTerminated.connect(lambda *_: self.complete(False))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 1)

    def show_document(self, content: bytes) -> None:
        try:
            self.resources.script = _ASSET.read_bytes()
        except OSError as error:
            raise DocumentError("Moteur Word absent de cette distribution.") from error
        self.resources.document = content
        self.pending = True
        self.timer.start(60_000)
        self.view.load(QUrl(_INDEX))

    def loaded(self, success: bool) -> None:
        if not success and self.view.url().toString() == _INDEX:
            self.complete(False)

    def title_changed(self, title: str) -> None:
        if title in {"dr-ready", "dr-error"}:
            self.complete(title == "dr-ready")

    def complete(self, success: bool) -> None:
        if not self.pending:
            return
        self.pending = False
        self.timer.stop()
        self.resources.document = b""
        if not success:
            self.view.stop()
        self.finished.emit(success)

    def clear(self) -> None:
        self.pending = False
        self.timer.stop()
        self.resources.document = b""
        self.view.setUrl(QUrl("about:blank"))
