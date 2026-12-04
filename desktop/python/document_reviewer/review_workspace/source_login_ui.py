"""Opt-in password manager for the isolated Confluence top-level page."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWebEngineCore import QWebEngineScript
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from .browser import SourcePage
from .login_form import can_reuse_login, login_scope, login_script
from .ports import CredentialStoreError, LoginScope, SourceCredentialStore, SourceLogin


class SourceLoginControls:
    def __init__(
        self,
        owner: QWidget,
        ready_page: Callable[[], SourcePage | None],
        store: SourceCredentialStore,
        saved_notice: Callable[[], None],
    ) -> None:
        self.owner = owner
        self.ready_page = ready_page
        self.store = store
        self.saved_notice = saved_notice

    def _active(self) -> tuple[SourcePage, LoginScope] | None:
        page = self.ready_page()
        if page is None or not page.policy.permits(page.url()):
            return None
        encoded = bytes(page.url().toEncoded().data()).decode("ascii")
        scope = login_scope(encoded)
        return (page, scope) if scope is not None else None

    def _warning(self, message: str) -> None:
        QMessageBox.warning(self.owner, "Connexion Confluence", message)

    def remember(self) -> None:
        active = self._active()
        if active is None:
            self._warning("Ouvrez d’abord la page de connexion HTTPS dans le panneau Confluence.")
            return
        page, scope = active

        def detected(result: object) -> None:
            if self._active() != active:
                return
            if result is not True:
                self._warning(
                    "Aucun formulaire de connexion compatible. Saisissez vos identifiants "
                    "directement dans la page, ou utilisez votre navigateur professionnel."
                )
                return
            self._prompt_and_save(page, scope)

        page.runJavaScript(
            login_script(scope), QWebEngineScript.ScriptWorldId.ApplicationWorld.value, detected
        )

    def _prompt_and_save(self, page: SourcePage, scope: LoginScope) -> None:
        dialog = QDialog(self.owner)
        dialog.setWindowTitle("Mémoriser la connexion Confluence")
        layout = QFormLayout(dialog)
        notice = QLabel(
            f"{scope.origin}{scope.path}\n\n"
            "Vérifiez cette adresse avant de saisir vos identifiants. "
            "Le coffre Windows conserve une seule connexion Confluence pour ce compte Windows. "
            "Cet enregistrement remplace le précédent. "
            "Le formulaire sera prérempli sur cette adresse ; vous validerez la connexion."
        )
        notice.setTextFormat(Qt.TextFormat.PlainText)
        notice.setWordWrap(True)
        notice.setMinimumWidth(390)
        layout.addRow(notice)
        username = QLineEdit()
        password = QLineEdit()
        username.setMaxLength(320)
        password.setMaxLength(512)
        password.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("Identifiant", username)
        layout.addRow("Mot de passe", password)
        save_button = QPushButton("Enregistrer dans le coffre Windows")
        save_button.setEnabled(False)
        save_button.setDefault(True)
        save_button.clicked.connect(dialog.accept)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(dialog.reject)
        layout.addRow(cancel, save_button)

        def validate() -> None:
            save_button.setEnabled(bool(username.text().strip() and password.text()))

        username.textChanged.connect(validate)
        password.textChanged.connect(validate)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            if self._active() != (page, scope):
                self._warning("La page a changé. Rien n’a été enregistré.")
                return
            login = SourceLogin(scope, username.text().strip(), password.text())
            self.store.save(login)
            if self.store.load() != login:
                raise CredentialStoreError
        except CredentialStoreError:
            self._warning("Le coffre Windows n’a pas confirmé l’enregistrement de la connexion.")
            return
        finally:
            password.clear()
            username.clear()
            dialog.deleteLater()
        self.saved_notice()
        self.fill()

    def fill(self, *, interactive: bool = False) -> None:
        active = self._active()
        if active is None:
            if interactive:
                self._warning("Ouvrez la page de connexion que vous avez mémorisée.")
            return
        page, scope = active
        world = QWebEngineScript.ScriptWorldId.ApplicationWorld.value

        def filled(result: object) -> None:
            if interactive and self._active() == active and result is not True:
                self._warning("Formulaire non reconnu ou déjà renseigné. Rien n’a été modifié.")

        def detected(result: object) -> None:
            if self._active() != active:
                return
            if result is not True:
                filled(False)
                return
            try:
                login = self.store.load()
            except CredentialStoreError:
                if interactive:
                    self._warning("Le coffre Windows n’est pas accessible.")
                return
            if login is None:
                if interactive:
                    self._warning(
                        "Le coffre Windows ne contient pas de connexion Confluence. "
                        "Choisissez « Mémoriser la connexion Confluence… », puis "
                        "« Enregistrer dans le coffre Windows »."
                    )
                return
            if not can_reuse_login(login.scope, scope):
                if interactive:
                    self._warning(
                        "Une connexion est enregistrée, mais pour une autre adresse. "
                        "Vérifiez que cette page est bien celle de votre organisation avant "
                        "de mémoriser la connexion sur cette page."
                    )
                return
            page.runJavaScript(login_script(scope, login), world, filled)

        page.runJavaScript(login_script(scope), world, detected)

    def forget(self) -> None:
        decision = QMessageBox.question(
            self.owner,
            "Oublier la connexion Confluence ?",
            "Le mot de passe sera retiré du coffre Windows. Votre session actuelle est conservée.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if decision != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.forget()
        except CredentialStoreError:
            self._warning("La connexion n’a pas pu être retirée du coffre Windows.")
