"""Qt controls for the update lifecycle; networking runs outside the UI thread."""

from collections.abc import Callable
from threading import Event

from PySide6.QtCore import QEvent, QObject, QThread, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QMainWindow, QPushButton, QWidget

from ..design_system import status
from .api import UPDATE_EXIT, Release


class UpdateWorker(QThread):
    def __init__(self, action: Callable[[Event], Release | None], parent: QObject) -> None:
        super().__init__(parent)
        self.action = action
        self.cancel = Event()
        self.result: Release | None = None
        self.failed = False

    def run(self) -> None:
        try:
            self.result = self.action(self.cancel)
        except Exception:
            self.failed = True


class UpdatePanel(QWidget):
    def __init__(
        self,
        app: QApplication,
        window: QMainWindow,
        build: int,
        check: Callable[[], Release | None],
        stage: Callable[[Release, Event], None],
        previous_result: str = "",
    ) -> None:
        super().__init__(window)
        self.app = app
        self.window = window
        self.check = check
        self.stage = stage
        self.release: Release | None = None
        self.worker: UpdateWorker | None = None
        self.downloading = False
        self.ready = False
        self.label = QLabel(f"Build {build}")
        self.button = QPushButton("Rechercher une mise à jour")
        layout = QHBoxLayout(self)
        layout.addWidget(self.label)
        layout.addWidget(self.button)
        self.button.clicked.connect(self.activate)
        window.installEventFilter(self)
        if previous_result == "success":
            status(self.label, f"Build {build} · Mise à jour installée", "success")
        elif previous_result == "error":
            status(self.label, "Échec de la mise à jour · Version précédente conservée", "error")
        else:
            QTimer.singleShot(0, self.activate)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.window and event.type() == QEvent.Type.Close and self.worker:
            status(self.label, "Annulez la mise à jour avant de fermer.", "error")
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    def activate(self) -> None:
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
            action: Callable[[Event], Release | None] = lambda _: self.check()
        else:
            status(self.label, f"Téléchargement du build {release.build}…")

            def download(cancel: Event) -> None:
                self.stage(release, cancel)

            action = download
        self.worker = UpdateWorker(action, self)
        self.worker.finished.connect(self.finished)
        self.button.setText("Annuler")
        self.worker.start()

    def finished(self) -> None:
        worker = self.worker
        if worker is None:
            return
        self.worker = None
        worker.deleteLater()
        self.button.setEnabled(True)
        if worker.cancel.is_set() or worker.failed:
            message = (
                "Mise à jour annulée" if worker.cancel.is_set() else "Mise à jour indisponible"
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
                status(self.label, f"Build {self.release.build} disponible", "success")
        self.button.setText(
            "Mettre à jour et redémarrer" if self.release else "Rechercher une mise à jour"
        )

    def restart(self) -> None:
        self.app.setQuitOnLastWindowClosed(False)
        if self.window.close():
            self.app.exit(UPDATE_EXIT)
        else:
            self.app.setQuitOnLastWindowClosed(True)
            status(self.label, "Terminez l'opération en cours, puis réessayez.", "error")
