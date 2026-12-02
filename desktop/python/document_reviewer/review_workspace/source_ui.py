from collections.abc import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..design_system import heading, status
from .navigation import origin


class SourcePanel(QWidget):
    def __init__(
        self, name: str, view: QWebEngineView, configure: Callable[[set[tuple[str, int]]], None]
    ) -> None:
        super().__init__()
        self.view = view
        self.configure = configure
        self.address = QLineEdit()
        self.address.setAccessibleName(f"Adresse HTTPS {name}")
        self.address.setPlaceholderText("Adresse HTTPS du référentiel")
        self.extra = QLineEdit()
        self.extra.setAccessibleName(f"Origines HTTPS supplémentaires {name}")
        self.extra.setPlaceholderText(
            "Origines SSO et ressources autorisées (séparées par des espaces)"
        )
        self.message = QLabel("Prêt")
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        layout = QVBoxLayout(self)
        layout.addWidget(heading(name))
        layout.addWidget(self.extra)
        bar = QHBoxLayout()
        back = QPushButton("Précédent")
        forward = QPushButton("Suivant")
        reload = QPushButton("Actualiser")
        smaller = QPushButton("−")
        larger = QPushButton("+")
        smaller.setAccessibleName(f"Réduire le zoom {name}")
        larger.setAccessibleName(f"Agrandir le zoom {name}")
        go = QPushButton("Ouvrir")
        address_bar = QHBoxLayout()
        address_bar.addWidget(self.address, 1)
        address_bar.addWidget(go)
        layout.addLayout(address_bar)
        for button in (back, forward, reload, smaller, larger):
            bar.addWidget(button)
        bar.addStretch()
        layout.addLayout(bar)
        layout.addWidget(view, 1)
        layout.addWidget(self.message)
        back.clicked.connect(view.back)
        forward.clicked.connect(view.forward)
        reload.clicked.connect(view.reload)
        smaller.clicked.connect(lambda: self.zoom(-0.1))
        larger.clicked.connect(lambda: self.zoom(0.1))
        go.clicked.connect(self.open_address)
        self.address.returnPressed.connect(self.open_address)
        self.blocked = False

        def update_history() -> None:
            back.setEnabled(view.history().canGoBack())
            forward.setEnabled(view.history().canGoForward())

        update_history()
        view.urlChanged.connect(lambda url: self.address.setText(url.toDisplayString()))
        view.urlChanged.connect(update_history)
        view.page().loadingChanged.connect(self.loading_changed)

    def open_address(self) -> None:
        url = QUrl(self.address.text().strip(), QUrl.ParsingMode.StrictMode)
        try:
            origins = {origin(self.address.text().strip())}
            if origin(bytes(url.toEncoded().data()).decode("ascii")) not in origins:
                raise ValueError
            if not url.isValid():
                raise ValueError
            origins.update(origin(item) for item in self.extra.text().split())
        except ValueError:
            status(self.message, "Vérifiez les adresses HTTPS autorisées.", "error")
            return
        self.configure(origins)
        self.view.setUrl(url)

    def zoom(self, delta: float) -> None:
        self.view.setZoomFactor(min(2.5, max(0.5, self.view.zoomFactor() + delta)))

    def navigation_blocked(self) -> None:
        self.blocked = True
        status(self.message, "Navigation refusée. Vérifiez les origines autorisées.", "error")

    def loading_changed(self, info: QWebEngineLoadingInfo) -> None:
        state = info.status()
        if state == QWebEngineLoadingInfo.LoadStatus.LoadStartedStatus:
            self.blocked = False
            status(self.message, "Chargement…")
        elif state == QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus:
            status(self.message, "Page chargée", "success")
        elif state == QWebEngineLoadingInfo.LoadStatus.LoadFailedStatus:
            if not self.blocked:
                status(
                    self.message, "Chargement impossible. Vérifiez l’accès puis réessayez.", "error"
                )
        else:
            status(self.message, "Chargement interrompu")
