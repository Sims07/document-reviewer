"""Qt controls for the update lifecycle; networking runs outside the UI thread."""

from collections.abc import Callable
from threading import Event

from PySide6.QtCore import QEvent, QObject, QThread, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..design_system import ActivityIndicator, status
from ..diagnostics import record_handled_exception
from .api import UPDATE_EXIT, Release, UpdateCheckError


def version_label(version: str, build: int) -> str:
    return f"{version} (build {build})" if version else f"Build {build}"


class UpdateWorker(QThread):
    def __init__(
        self, action: Callable[[Event], Release | None], parent: QObject, operation: str
    ) -> None:
        super().__init__(parent)
        self.action = action
        self.operation = operation
        self.cancel = Event()
        self.result: Release | None = None
        self.error = ""

    def run(self) -> None:
        try:
            self.result = self.action(self.cancel)
        except UpdateCheckError as error:
            if not self.cancel.is_set():
                record_handled_exception(error, self.operation)
            self.error = str(error)
        except Exception as error:
            if not self.cancel.is_set():
                record_handled_exception(error, self.operation)
            self.error = "Une erreur est survenue."


class UpdatePanel(QWidget):
    def __init__(
        self,
        app: QApplication,
        window: QMainWindow,
        build: int,
        check: Callable[[], Release | None],
        stage: Callable[[Release, Event], None],
        previous_result: str = "",
        *,
        version: str = "",
        prepare_restart: Callable[[Callable[[], None], Callable[[str], None]], None] | None = None,
    ) -> None:
        super().__init__(window)
        self.app = app
        self.host_window = window
        self.prepare_restart = prepare_restart
        self.preparing_restart = False
        self.check = check
        self.stage = stage
        self.release: Release | None = None
        self.worker: UpdateWorker | None = None
        self.downloading = False
        self.ready = False
        self.installed = version_label(version, build)
        self.label = QLabel()
        self.indicator = ActivityIndicator()
        self.indicator.setFixedWidth(64)
        self.button = QPushButton("Rechercher une mise à jour")
        layout = QHBoxLayout(self)
        layout.addWidget(QLabel(self.installed))
        layout.addWidget(self.label)
        layout.addWidget(self.indicator)
        layout.addWidget(self.button)
        self.button.clicked.connect(self.activate)
        window.installEventFilter(self)
        if previous_result == "success":
            status(self.label, "Mise à jour installée", "success")
        elif previous_result == "error":
            status(self.label, "Échec de la mise à jour · Version précédente conservée", "error")
        else:
            QTimer.singleShot(0, self.activate)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.host_window and event.type() == QEvent.Type.Close and self.worker:
            status(self.label, "Annulez la mise à jour avant de fermer.", "error")
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    def activate(self) -> None:
        if self.preparing_restart:
            return
        if self.worker is not None:
            self.worker.cancel.set()
            self.button.setEnabled(False)
            status(self.label, "Annulation en cours…")
            return
        if self.ready:
            self.restart()
            return
        release = self.release
        self.downloading = release is not None
        if release is None:
            status(self.label, "Recherche de mise à jour…")
        else:
            if not self.confirm_update(release):
                return
            status(
                self.label, f"Téléchargement de {version_label(release.version, release.build)}…"
            )

        def action(cancel: Event) -> Release | None:
            if release is None:
                return self.check()
            self.stage(release, cancel)
            return None

        self.worker = UpdateWorker(
            action, self, "update_stage" if self.downloading else "update_check"
        )
        self.worker.finished.connect(self.finished)
        self.button.setText("Annuler")
        self.indicator.set_activity(self.label.text())
        self.worker.start()

    def confirm_update(self, release: Release) -> bool:
        dialog = QDialog(self)
        dialog.setWindowTitle("Mise à jour de Document Reviewer")
        layout = QVBoxLayout(dialog)
        versions = QLabel(
            f"Version installée · {self.installed}\n"
            f"Version proposée · {version_label(release.version, release.build)}"
        )
        layout.addWidget(versions)
        notes = QPlainTextEdit(release.notes or "Aucune note de version publiée pour ce build.")
        notes.setReadOnly(True)
        notes.setAccessibleName("Nouveautés de la version proposée")
        layout.addWidget(notes)
        if self.prepare_restart is not None:
            explanation = QLabel(
                "Le DAL en cours sera enregistré et fermé dans Word avant le redémarrage."
            )
            explanation.setWordWrap(True)
            layout.addWidget(explanation)
        buttons = QDialogButtonBox()
        buttons.addButton("Mettre à jour et redémarrer", QDialogButtonBox.ButtonRole.AcceptRole)
        cancel = buttons.addButton("Annuler", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        cancel.setDefault(True)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def finished(self) -> None:
        worker = self.worker
        if worker is None:
            return
        self.worker = None
        self.indicator.set_activity()
        worker.deleteLater()
        self.button.setEnabled(True)
        if worker.cancel.is_set():
            status(self.label, "Mise à jour annulée")
        elif worker.error:
            message = (
                "Téléchargement de la mise à jour échoué." if self.downloading else worker.error
            )
            status(self.label, message, "error")
        elif self.downloading:
            self.ready = True
            status(self.label, "Archive vérifiée · Prête à installer", "success")
            self.button.setText("Redémarrer et installer")
            self.restart()
            return
        else:
            self.release = worker.result
            if self.release is None:
                status(self.label, "Application à jour", "success")
            else:
                available = version_label(self.release.version, self.release.build)
                status(self.label, f"{available} disponible", "success")
        self.button.setText("Voir la mise à jour" if self.release else "Rechercher une mise à jour")

    def restart(self) -> None:
        if self.preparing_restart:
            return
        if self.prepare_restart is None:
            self._restart_now()
            return
        self.preparing_restart = True
        self.button.setEnabled(False)
        status(self.label, "Préparation du redémarrage…")
        self.prepare_restart(self._restart_now, self._restart_blocked)

    def _restart_blocked(self, reason: str) -> None:
        self.preparing_restart = False
        self.button.setEnabled(True)
        status(self.label, reason, "error")

    def _restart_now(self) -> None:
        self.preparing_restart = False
        self.button.setEnabled(True)
        self.app.setQuitOnLastWindowClosed(False)
        if self.host_window.close():
            self.app.exit(UPDATE_EXIT)
        else:
            self.app.setQuitOnLastWindowClosed(True)
            status(
                self.label,
                "Fermez les fenêtres de dialogue ouvertes, puis retentez le redémarrage.",
                "error",
            )
