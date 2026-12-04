"""Qt WebEngine adapter. Each panel owns an ephemeral browser profile."""

import logging
from collections.abc import Sequence

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView

from .navigation import origin, origin_address


class OriginPolicy(QObject):
    origin_blocked = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.allowed: frozenset[tuple[str, int]] = frozenset()

    def add(self, origins: set[tuple[str, int]]) -> None:
        self.allowed = self.allowed.union(origins)

    def replace(self, origins: set[tuple[str, int]]) -> None:
        self.allowed = frozenset(origins)

    def permits(self, url: QUrl) -> bool:
        return request_origin(url) in self.allowed


def request_origin(url: QUrl) -> tuple[str, int] | None:
    try:
        if url.isValid():
            return origin(bytes(url.toEncoded().data()).decode("ascii"))
    except ValueError:
        pass
    return None


class Interceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, policy: OriginPolicy, parent: QObject) -> None:
        super().__init__(parent)
        self.policy = policy
        self.reported: set[tuple[str, int]] = set()

    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:
        if info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame:
            self.reported.clear()
        candidate = request_origin(info.requestUrl())
        allowed = candidate in self.policy.allowed
        info.block(not allowed)
        if (
            not allowed
            and candidate is not None
            and candidate not in self.reported
            and len(self.reported) < 32
        ):
            self.reported.add(candidate)
            self.policy.origin_blocked.emit(origin_address(candidate))


class SourcePage(QWebEnginePage):
    blocked = Signal()
    origin_blocked = Signal(str)

    def __init__(
        self, profile: QWebEngineProfile, view: QWebEngineView, policy: OriginPolicy
    ) -> None:
        super().__init__(profile, view)
        self.console_levels: set[QWebEnginePage.JavaScriptConsoleMessageLevel] = set()
        self.renderProcessTerminated.connect(self.log_renderer_exit)
        self.policy = policy
        self.newWindowRequested.connect(lambda request: self.blocked.emit())
        self.permissionRequested.connect(lambda permission: permission.deny())
        self.certificateError.connect(lambda error: error.rejectCertificate())
        self.fileSystemAccessRequested.connect(lambda request: request.reject())
        self.fullScreenRequested.connect(lambda request: request.reject())
        self.selectClientCertificate.connect(lambda selection: selection.selectNone())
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

    def fresh_page(self, view: QWebEngineView) -> "SourcePage":
        return SourcePage(self.profile(), view, self.policy)

    def log_renderer_exit(
        self, reason: QWebEnginePage.RenderProcessTerminationStatus, code: int
    ) -> None:
        logging.getLogger("document_reviewer.diagnostics").warning(
            "web_renderer_exit reason=%d code=%d", reason.value, code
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
            logger.warning("web_js_warning")
        elif level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            logger.error("web_js_error")

    def acceptNavigationRequest(
        self, url: QUrl | str, navigation_type: QWebEnginePage.NavigationType, is_main_frame: bool
    ) -> bool:
        candidate = QUrl(url)
        allowed = candidate.toString() == "about:blank" or self.policy.permits(candidate)
        if not allowed and is_main_frame:
            self.blocked.emit()
            rejected = request_origin(candidate)
            if rejected is not None:
                self.origin_blocked.emit(origin_address(rejected))
        return allowed

    def chooseFiles(
        self,
        mode: QWebEnginePage.FileSelectionMode,
        old_files: Sequence[str],
        accepted: Sequence[str],
    ) -> list[str]:
        return []


def create_browser(owner: QObject) -> tuple[QWebEngineView, SourcePage, OriginPolicy]:
    # The shell outlives the views and disposes profiles after their pages.
    view = QWebEngineView()
    policy = OriginPolicy()
    profile = QWebEngineProfile(owner)
    profile.downloadRequested.connect(lambda download: download.cancel())
    profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
    interceptor = Interceptor(policy, profile)
    profile.setUrlRequestInterceptor(interceptor)
    page = SourcePage(profile, view, policy)
    view.setPage(page)
    view.setAcceptDrops(False)
    return view, page, policy
