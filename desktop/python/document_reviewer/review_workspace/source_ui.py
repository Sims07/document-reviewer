from collections.abc import Callable
from uuid import UUID

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..design_system import heading, status
from .navigation import origin, stable_reference


class SourcePanel(QWidget):
    def __init__(
        self,
        name: str,
        kind: str,
        view: QWebEngineView,
        configure: Callable[[set[tuple[str, int]]], None],
        save_reference: Callable[[str, UUID, str, str], None],
        remove_reference: Callable[[str, UUID], None],
    ) -> None:
        super().__init__()
        self.source_name = name
        self.view = view
        self.configure = configure
        self.kind = kind
        self.save_reference = save_reference
        self.remove_reference = remove_reference
        self.item_id: UUID | None = None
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
        self.associate = QPushButton("Associer cette page au DAL")
        self.remove_association = QPushButton("Supprimer l’association")
        self.associate.setEnabled(False)
        self.remove_association.setEnabled(False)
        address_bar = QHBoxLayout()
        address_bar.addWidget(self.address, 1)
        address_bar.addWidget(go)
        layout.addLayout(address_bar)
        for button in (back, forward, reload, smaller, larger):
            bar.addWidget(button)
        bar.addStretch()
        layout.addLayout(bar)
        layout.addWidget(self.associate)
        layout.addWidget(self.remove_association)
        layout.addWidget(view, 1)
        layout.addWidget(self.message)
        back.clicked.connect(view.back)
        forward.clicked.connect(view.forward)
        reload.clicked.connect(view.reload)
        smaller.clicked.connect(lambda: self.zoom(-0.1))
        larger.clicked.connect(lambda: self.zoom(0.1))
        go.clicked.connect(self.open_address)
        self.address.returnPressed.connect(self.open_address)
        self.associate.clicked.connect(self.associate_current_page)
        self.remove_association.clicked.connect(self.delete_association)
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

    def select_item(self, item_id: UUID, url: str | None) -> None:
        self.item_id = item_id
        self.associate.setEnabled(True)
        self.remove_association.setEnabled(bool(url))
        self.view.history().clear()
        if not url:
            self.view.setUrl(QUrl("about:blank"))
            self.address.clear()
            status(self.message, "Aucune référence associée à ce DAL.")
            return
        try:
            stable = stable_reference(url)
            parsed = QUrl(stable, QUrl.ParsingMode.StrictMode)
            self.configure({origin(stable)})
        except ValueError:
            self.view.setUrl(QUrl("about:blank"))
            self.address.clear()
            status(self.message, "Référence invalide : navigation effacée.", "error")
            return
        self.address.setText(stable)
        self.view.setUrl(parsed)

    def clear_item(self) -> None:
        self.item_id = None
        self.associate.setEnabled(False)
        self.remove_association.setEnabled(False)
        self.view.history().clear()
        self.view.setUrl(QUrl("about:blank"))
        self.address.clear()
        status(self.message, "Aucun DAL sélectionné.")

    def associate_current_page(self) -> None:
        if self.item_id is None:
            status(self.message, "Sélectionnez un DAL avant d’associer une page.", "error")
            return
        try:
            value = stable_reference(self.view.url().toString())
        except ValueError as error:
            status(self.message, str(error), "error")
            return
        question = QMessageBox.question(
            self,
            "Associer cette page au DAL",
            f"Enregistrer ce lien métier pour le DAL courant ?\n\n{value}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if question is not QMessageBox.StandardButton.Yes:
            return
        label = f"{self.view.url().host()}{self.view.url().path()}"[:200]
        self.save_reference(self.kind, self.item_id, value, label)
        self.remove_association.setEnabled(True)
        status(self.message, "Référence associée au DAL courant.", "success")

    def delete_association(self) -> None:
        if self.item_id is None:
            return
        answer = QMessageBox.question(
            self,
            "Supprimer l’association",
            f"Supprimer la référence {self.source_name} de ce DAL ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer is not QMessageBox.StandardButton.Yes:
            return
        self.remove_reference(self.kind, self.item_id)
        self.select_item(self.item_id, None)
        status(self.message, "Association supprimée.", "success")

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
