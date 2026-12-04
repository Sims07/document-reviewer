"""Host the Word Desktop window for the selected DAL."""

import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..design_system import CompactToolbar, status
from .ports import DocumentError


class PrepareCopy(QThread):
    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, prepare: Callable[[], Path], parent: QWidget) -> None:
        super().__init__(parent)
        self.prepare = prepare

    def run(self) -> None:
        try:
            self.ready.emit(self.prepare())
        except DocumentError as error:
            self.failed.emit(str(error))
        except OSError:
            self.failed.emit("Copie Word indisponible.")


def select_word_window(
    windows: list[tuple[int, str, str]], previous: set[int], token: str
) -> int | None:
    matches = [
        handle
        for handle, class_name, title in windows
        if handle not in previous and class_name == "OpusApp" and token and token in title
    ]
    return matches[0] if len(matches) == 1 else None


class NativeWordPane(QWidget):
    """Only attaches the uniquely named review copy, never an existing window."""

    released = Signal()

    def __init__(self, reopen: Callable[[], None], maximize: Callable[[], None]) -> None:
        super().__init__()
        self.job: PrepareCopy | None = None
        self.handle: int | None = None
        self.foreign: QWindow | None = None
        self.container: QWidget | None = None
        self.path: Path | None = None
        self.previous: set[int] = set()
        self.deadline = 0.0
        self.confirm_deadline = 0.0
        self.original_style = 0
        self.original_ex_style = 0
        self.restore_placement: Callable[[], None] | None = None
        self.message = QLabel("Ouvrez un DAL pour l’afficher dans Word.")
        self.message.setWordWrap(True)
        self.toolbar = CompactToolbar("Document", "Actions du document")
        self.reopen_action = self.toolbar.command("Rouvrir dans Word", reopen, "↻")
        self.maximize_action = self.toolbar.command("Maximiser le panneau", maximize, "⤢")
        self.detach_action = self.toolbar.command("Détacher Word", self.detach_command, "↗")
        self.detach_action.setEnabled(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.message)
        self.host = QWidget()
        self.host_layout = QVBoxLayout(self.host)
        self.host_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.host, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.poll)

    def busy(self) -> bool:
        return self.job is not None or self.timer.isActive() or self.handle is not None

    def start(self, prepare: Callable[[], Path]) -> None:
        if self.busy():
            return
        if sys.platform != "win32":
            self.fail("Word natif nécessite Windows.")
            return
        self.reopen_action.setEnabled(False)
        status(self.message, "Préparation de la copie de relecture…")
        self.job = PrepareCopy(prepare, self)
        self.job.ready.connect(self.open_copy)
        self.job.failed.connect(self.fail)
        self.job.finished.connect(self.finish_prepare)
        self.job.finished.connect(self.job.deleteLater)
        self.job.start()

    def finish_prepare(self) -> None:
        self.job = None
        self.reopen_action.setEnabled(not self.busy())

    @staticmethod
    def windows(*, visible_only: bool) -> list[tuple[int, str, str]]:
        import pywintypes
        import win32gui

        result: list[tuple[int, str, str]] = []

        def collect(handle: int, unused: object) -> bool:
            del unused
            try:
                if not visible_only or win32gui.IsWindowVisible(handle):
                    result.append(
                        (handle, win32gui.GetClassName(handle), win32gui.GetWindowText(handle))
                    )
            except pywintypes.error:
                return True
            return True

        win32gui.EnumWindows(collect, None)
        return result

    def open_copy(self, path: Path) -> None:
        import pywintypes
        import win32gui

        try:
            before = self.windows(visible_only=False)
            if any(
                cls == "OpusApp" and win32gui.IsWindowVisible(handle) for handle, cls, _ in before
            ):
                self.fail("Fermez les autres fenêtres Word avant d’activer Word natif.")
                return
            self.previous = {handle for handle, _, _ in before}
            self.path = path
            os.startfile(str(path))
        except (OSError, ImportError, pywintypes.error):
            self.fail("Impossible d’ouvrir Word Desktop.")
            return
        self.deadline = time.monotonic() + 60
        status(self.message, "Ouverture de Word Desktop…")
        self.timer.start()

    def poll(self) -> None:
        import win32gui

        if self.handle is not None:
            if not win32gui.IsWindow(self.handle):
                self.clear_container()
                status(self.message, "Word fermé. La copie de relecture est conservée.")
                self.released.emit()
            return
        if self.path is not None:
            candidate = select_word_window(
                self.windows(visible_only=True), self.previous, self.path.stem
            )
            if candidate is not None:
                self.attach(candidate)
                return
        if time.monotonic() >= self.deadline:
            self.fail("Fenêtre Word introuvable. Vérifiez Word et l’association des fichiers DOCX.")

    def attach(self, handle: int) -> None:
        import pywintypes
        import win32con
        import win32gui

        try:
            self.original_style = int(win32gui.GetWindowLong(handle, win32con.GWL_STYLE))
            self.original_ex_style = int(win32gui.GetWindowLong(handle, win32con.GWL_EXSTYLE))
            placement = win32gui.GetWindowPlacement(handle)

            def restore() -> None:
                win32gui.SetWindowPlacement(handle, placement)

            self.restore_placement = restore
            foreign = QWindow.fromWinId(handle)
            if foreign is None:
                self.fail("Qt ne peut pas intégrer cette fenêtre Word.")
                return
            self.host.winId()
            self.handle = handle
            self.foreign = foreign
            self.container = QWidget.createWindowContainer(foreign, self.host)
            self.container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.host_layout.addWidget(self.container)
            self.detach_action.setEnabled(True)
            status(self.message, "Word détecté — vérification du rattachement…")
            self.confirm_deadline = time.monotonic() + 5.0
            QTimer.singleShot(250, self.confirm)
        except (pywintypes.error, RuntimeError):
            if self.handle is not None and not self.detach():
                self.detach_action.setEnabled(True)
                status(self.message, "Intégration incertaine. Détachez Word.", "error")
            else:
                self.fail("Intégration Word refusée.")

    def confirm(self) -> None:
        import pywintypes
        import win32con
        import win32gui

        if self.handle is None:
            return
        try:
            if win32gui.IsChild(int(self.host.winId()), self.handle) or (
                win32gui.GetAncestor(self.handle, win32con.GA_ROOT) == int(self.window().winId())
            ):
                status(self.message, "Word natif — copie locale de relecture.", "success")
                return
        except pywintypes.error:
            pass
        if time.monotonic() < self.confirm_deadline:
            QTimer.singleShot(250, self.confirm)
        else:
            status(
                self.message,
                "Word détecté. Si la fenêtre reste séparée, détachez-la puis réessayez.",
            )

    def detach_command(self) -> None:
        self.detach()

    def detach(self) -> bool:
        if self.handle is None:
            return not self.busy()
        import pywintypes
        import win32con
        import win32gui

        handle = self.handle
        try:
            if win32gui.IsWindow(handle):
                if self.path is None or self.path.stem not in win32gui.GetWindowText(handle):
                    status(self.message, "Identité de Word incertaine. Fermez Word normalement.")
                    return False
                if self.foreign is not None:
                    self.foreign.setParent(None)
                win32gui.SetParent(handle, 0)
                win32gui.SetWindowLong(handle, win32con.GWL_STYLE, self.original_style)
                win32gui.SetWindowLong(handle, win32con.GWL_EXSTYLE, self.original_ex_style)
                if self.restore_placement is not None:
                    self.restore_placement()
                win32gui.SetWindowPos(
                    handle,
                    0,
                    0,
                    0,
                    0,
                    0,
                    win32con.SWP_NOMOVE
                    | win32con.SWP_NOSIZE
                    | win32con.SWP_NOZORDER
                    | win32con.SWP_FRAMECHANGED,
                )
                win32gui.ShowWindow(handle, win32con.SW_SHOW)
                if win32gui.GetParent(handle):
                    raise RuntimeError("parent")
        except (pywintypes.error, RuntimeError):
            status(self.message, "Détachement refusé. Ne forcez pas la fermeture.", "error")
            return False
        self.clear_container()
        status(self.message, "Word détaché. Enregistrez puis fermez le document dans Word.")
        self.released.emit()
        return True

    def clear_container(self) -> None:
        self.timer.stop()
        if self.container is not None:
            self.host_layout.removeWidget(self.container)
            self.container.hide()
            self.container.deleteLater()
        self.container = None
        self.foreign = None
        self.handle = None
        self.restore_placement = None
        self.detach_action.setEnabled(False)
        self.reopen_action.setEnabled(not self.busy())

    def fail(self, message: str) -> None:
        self.timer.stop()
        status(self.message, message, "error")
        self.reopen_action.setEnabled(not self.busy())
