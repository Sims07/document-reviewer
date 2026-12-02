"""Qt WebEngine adapter. Each panel owns an ephemeral browser profile."""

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

from .navigation import origin


class OriginPolicy:
    def __init__(self) -> None:
        self.allowed: frozenset[tuple[str, int]] = frozenset()

    def add(self, origins: set[tuple[str, int]]) -> None:
        self.allowed = self.allowed.union(origins)

    def replace(self, origins: set[tuple[str, int]]) -> None:
        self.allowed = frozenset(origins)

    def permits(self, url: QUrl) -> bool:
        try:
            return (
                url.isValid()
                and origin(bytes(url.toEncoded().data()).decode("ascii")) in self.allowed
            )
        except ValueError:
            return False


class Interceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, policy: OriginPolicy, parent: QObject) -> None:
        super().__init__(parent)
        self.policy = policy

    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:
        info.block(not self.policy.permits(info.requestUrl()))


class SourcePage(QWebEnginePage):
    blocked = Signal()

    def __init__(
        self, profile: QWebEngineProfile, view: QWebEngineView, policy: OriginPolicy
    ) -> None:
        super().__init__(profile, view)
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

    def acceptNavigationRequest(
        self, url: QUrl | str, navigation_type: QWebEnginePage.NavigationType, is_main_frame: bool
    ) -> bool:
        candidate = QUrl(url)
        allowed = candidate.toString() == "about:blank" or self.policy.permits(candidate)
        if not allowed and is_main_frame:
            self.blocked.emit()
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
    profile.setUrlRequestInterceptor(Interceptor(policy, profile))
    page = SourcePage(profile, view, policy)
    view.setPage(page)
    view.setAcceptDrops(False)
    return view, page, policy
