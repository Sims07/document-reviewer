from collections.abc import Callable

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..design_system import status
from .navigation import origin, origin_address


def https_url(value: str) -> QUrl:
    parsed = QUrl(value, QUrl.ParsingMode.StrictMode)
    if not parsed.isValid() or origin(value) != origin(bytes(parsed.toEncoded().data()).decode()):
        raise ValueError("Adresse HTTPS invalide")
    return parsed


def site_address(value: str) -> str:
    parsed = https_url(value)
    if parsed.path() not in ("", "/") or parsed.hasQuery() or parsed.hasFragment():
        raise ValueError("Saisissez uniquement l’adresse du site, sans le chemin de la page.")
    return origin_address(origin(value))


class SourceAccessDialog(QDialog):
    def __init__(
        self,
        name: str,
        primary: str,
        additional: set[str],
        save_access: Callable[[str, set[str]], bool],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.save_access = save_access
        self.setWindowTitle(f"Accès à {name}")
        self.resize(510, 300)
        layout = QVBoxLayout(self)
        explanation = QLabel(
            "L’adresse principale est celle du site. Certains sites supplémentaires sont "
            "nécessaires pour la connexion professionnelle (SSO) ou pour afficher des "
            "éléments de la page. Ajoutez uniquement les adresses de confiance, une par ligne."
        )
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        form = QFormLayout()
        self.primary = QLineEdit(primary)
        self.additional = QPlainTextEdit("\n".join(sorted(additional)))
        form.addRow("&Adresse principale du référentiel", self.primary)
        form.addRow("&Sites supplémentaires autorisés", self.additional)
        self.additional.setAccessibleName("Sites supplémentaires autorisés")
        layout.addLayout(form)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox()
        approve = buttons.addButton(
            "Enregistrer les autorisations", QDialogButtonBox.ButtonRole.AcceptRole
        )
        cancel = buttons.addButton("Annuler", QDialogButtonBox.ButtonRole.RejectRole)
        cancel.setDefault(True)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.approve = approve

    def save(self) -> None:
        primary = self.primary.text().strip()
        try:
            main = site_address(primary) if primary else ""
            extras = {
                site_address(line.strip())
                for line in self.additional.toPlainText().splitlines()
                if line.strip()
            }
        except ValueError:
            status(
                self.error,
                "Saisissez des adresses de site HTTPS, sans page ni identifiants.",
                "error",
            )
            return
        if not self.save_access(main, extras - {main}):
            status(self.error, "Impossible d’enregistrer les autorisations sur ce poste.", "error")
            return
        self.accept()
