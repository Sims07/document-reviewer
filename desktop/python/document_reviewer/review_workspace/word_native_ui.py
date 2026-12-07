"""Host the Word Desktop window for the selected DAL."""

import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..design_system import (
    ActivityIndicator,
    CompactToolbar,
    ReviewFeedback,
    ToolbarGlyph,
    VisualState,
    status,
)
from ..diagnostics import LOG, record_handled_exception
from .history_ui import HistoryPreview
from .word_lifecycle import WordSaveCloseResult, save_and_close_word


@dataclass(frozen=True)
class DetachedWord:
    path: Path
    handle: int
    owner: tuple[int, int]


class WordExitJob(QThread):
    """Run Word's COM calls outside the Qt thread, without passing Qt objects to COM."""

    def __init__(self, target: DetachedWord, parent: QObject) -> None:
        super().__init__(parent)
        self.target = target
        self.result = WordSaveCloseResult(False, "Word n’a pas confirmé la fermeture du DAL.")

    def run(self) -> None:
        try:
            self.result = save_and_close_word(
                self.target.path, self.target.handle, self.target.owner
            )
        except Exception as error:
            record_handled_exception(error, "word_worker")


def matches_word_title(title: str, stem: str) -> bool:
    if not stem:
        return False
    title, stem = title.casefold(), stem.casefold()
    return any(
        title == name or title.startswith((name + " - ", name + " ["))
        for name in (stem, stem + ".docx")
    )


def select_word_window(
    windows: list[tuple[int, str, str]], previous: set[int], token: str
) -> int | None:
    matches = [
        handle
        for handle, class_name, title in windows
        if handle not in previous and class_name == "OpusApp" and matches_word_title(title, token)
    ]
    return matches[0] if len(matches) == 1 else None


class NativeWordPane(QWidget):
    """Attach a single newly opened Word window matching the selected DAL."""

    released = Signal()

    def __init__(self, reopen: Callable[[], None], maximize: Callable[[], None]) -> None:
        super().__init__()
        self.handle: int | None = None
        self.attached_owner: tuple[int, int] | None = None
        self.save_in_progress = False
        self.foreign: QWindow | None = None
        self.container: QWidget | None = None
        self.path: Path | None = None
        self.open_separately = False
        self.opened_separately = False
        self.previous: set[int] = set()
        self.deadline = 0.0
        self.confirm_deadline = 0.0
        self.original_style = 0
        self.original_ex_style = 0
        self.restore_placement: Callable[[], None] | None = None
        self.detached_for_minimize: DetachedWord | None = None
        self.detached_for_close: DetachedWord | None = None
        self.open_paused_at: float | None = None
        self.setProperty("reviewPane", True)
        self.message = ReviewFeedback(
            "Ouvrez un DAL pour l’afficher dans Word.",
            quiet=frozenset({"Word natif — DAL original."}),
        )
        self.toolbar = CompactToolbar("Word", "Actions du document", review=True)
        self.reopen_action = self.toolbar.command(
            "Rouvrir dans Word", reopen, glyph=ToolbarGlyph.RELOAD
        )
        self.maximize_action = self.toolbar.command(
            "Maximiser le panneau", maximize, glyph=ToolbarGlyph.EXPAND
        )
        self.detach_action = self.toolbar.command(
            "Détacher Word", self.detach_command, glyph=ToolbarGlyph.DETACH
        )
        self.detach_action.setEnabled(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.message)
        self.history = HistoryPreview()
        layout.addWidget(self.history)
        self.opening_indicator = ActivityIndicator()
        layout.addWidget(self.opening_indicator)
        self.host = QWidget()
        self.host_layout = QVBoxLayout(self.host)
        self.host_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.host, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.poll)

    def attached(self) -> bool:
        return self.handle is not None

    def busy(self) -> bool:
        return self.timer.isActive() or self.attached()

    def start(self, path: Path) -> None:
        if self.busy():
            return
        if sys.platform != "win32":
            self.fail("Word natif nécessite Windows.")
            return
        if path.suffix.lower() != ".docx" or not path.is_file():
            self.fail("Le DAL DOCX est introuvable.")
            return
        self.reopen_action.setEnabled(False)
        self.opened_separately = False
        self.toolbar.set_badge("")
        if self.open_separately:
            self.open_document_separately(path)
            return
        if not self.reattach_after_minimize(path):
            self.open_document(path)

    def open_document_separately(self, path: Path) -> None:
        # The Word window belongs to the user in this mode. Do not locate, wrap,
        # reparent, save or otherwise control any native Office window.
        try:
            os.startfile(str(path))
        except (OSError, RuntimeError) as error:
            record_handled_exception(error, "word_open")
            self.fail("Impossible d’ouvrir le DAL dans une fenêtre Word séparée.")
            return
        self.path = path
        self.opened_separately = True
        self.toolbar.set_badge("Séparé", VisualState.SUCCESS)
        self.reopen_action.setEnabled(True)
        status(
            self.message,
            "DAL ouvert dans une fenêtre Word séparée. Enregistrez-le dans Word "
            "avant d’actualiser les remarques ou de terminer la relecture. "
            "Document Reviewer ne ferme pas cette fenêtre.",
        )
        LOG.info("word_external_open_requested")

    def reattach_after_minimize(self, path: Path) -> bool:
        detached = self.detached_for_minimize
        if detached is None or detached.path != path:
            return False
        self.detached_for_minimize = None
        self.detached_for_close = None
        import pywintypes
        import win32gui
        import win32process

        handle = detached.handle
        try:
            if (
                not win32gui.IsWindow(handle)
                or win32gui.GetParent(handle)
                or win32gui.GetClassName(handle) != "OpusApp"
                or win32process.GetWindowThreadProcessId(handle) != detached.owner
                or not matches_word_title(win32gui.GetWindowText(handle), path.stem)
            ):
                return False
        except pywintypes.error:
            return False
        self.path = path
        self.opening_indicator.set_activity("Rattachement de Word Desktop…")
        self.timer.start()
        self.attach(handle)
        return True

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

    @staticmethod
    def _owns_window(target: DetachedWord) -> bool:
        import pywintypes
        import win32gui
        import win32process

        try:
            return bool(
                win32gui.IsWindow(target.handle)
                and win32gui.GetClassName(target.handle) == "OpusApp"
                and win32process.GetWindowThreadProcessId(target.handle) == target.owner
            )
        except pywintypes.error as error:
            raise OSError("Impossible de vérifier la fenêtre Word.") from error

    @staticmethod
    def _native_window_exists(handle: int) -> bool:
        import win32gui

        return bool(win32gui.IsWindow(handle))

    def save_close_target(self) -> DetachedWord | None:
        if self.handle is not None:
            if self.path is None or self.attached_owner is None:
                raise OSError("Impossible d’identifier le DAL dans Word.")
            target = DetachedWord(self.path, self.handle, self.attached_owner)
            if self._owns_window(target):
                return target
            if self._native_window_exists(target.handle):
                raise OSError("La fenêtre Word a changé. Fermez le DAL directement dans Word.")
            self.clear_container()
            return None
        detached = self.detached_for_close
        if detached is not None and not self._owns_window(detached):
            self.detached_for_close = None
            self.detached_for_minimize = None
            return None
        return detached

    def set_save_in_progress(self, busy: bool) -> None:
        self.save_in_progress = busy
        self.detach_action.setEnabled(self.attached() and not busy)
        self.reopen_action.setEnabled(not self.busy() and not busy)

    def confirm_saved_close(self, target: DetachedWord) -> bool:
        if self._owns_window(target):
            import pywintypes
            import win32gui

            # COM already confirmed the document is absent. Only a recognisable
            # blank frame may remain; restore it before releasing the Qt host.
            try:
                if not self._is_blank_word(win32gui.GetWindowText(target.handle)):
                    return False
                if self.handle == target.handle:
                    return self.detach(closed_document=target)
            except pywintypes.error as error:
                raise OSError("Impossible de libérer la fenêtre Word.") from error
        if self.handle == target.handle:
            if self._native_window_exists(target.handle):
                return False
            self.clear_container()
        if self.detached_for_close == target:
            self.detached_for_close = None
            self.detached_for_minimize = None
        return True

    @staticmethod
    def _is_blank_word(title: str) -> bool:
        return title.strip().casefold() in {"word", "microsoft word"}

    def visible_word_open(self) -> bool | None:
        """Return None if the desktop cannot be inspected safely."""
        if sys.platform != "win32":
            return False
        try:
            import pywintypes
        except ImportError:
            return None
        try:
            return any(
                kind == "OpusApp" and not self._is_blank_word(title)
                for _, kind, title in self.windows(visible_only=True)
            )
        except (ImportError, OSError, pywintypes.error):
            return None

    def open_document(self, path: Path) -> None:
        import pywintypes
        import win32gui

        try:
            before = self.windows(visible_only=False)
            blank = {
                handle
                for handle, cls, title in before
                if cls == "OpusApp" and self._is_blank_word(title)
            }
            if any(
                cls == "OpusApp" and handle not in blank and win32gui.IsWindowVisible(handle)
                for handle, cls, _title in before
            ):
                self.fail("Fermez les autres fenêtres Word avant d’activer Word natif.")
                return
            self.previous = {handle for handle, _, _ in before} - blank
            self.path = path
            os.startfile(str(path))
        except (OSError, ImportError, pywintypes.error) as error:
            record_handled_exception(error, "word_open")
            self.fail("Impossible d’ouvrir Word Desktop.")
            return
        self.open_paused_at = None
        self.deadline = time.monotonic() + 60
        status(self.message, "Ouverture de Word Desktop…")
        self.opening_indicator.set_activity(self.message.text())
        self.timer.start()

    def poll(self) -> None:
        if self.handle is None and self.window().isMinimized():
            if self.open_paused_at is None:
                self.open_paused_at = time.monotonic()
            return
        if self.open_paused_at is not None:
            self.deadline += time.monotonic() - self.open_paused_at
            self.open_paused_at = None
        import win32gui

        if self.handle is not None:
            if not win32gui.IsWindow(self.handle):
                LOG.info("word_native_window_lost")
                self.clear_container()
                LOG.info("word_native_container_released")
                status(
                    self.message, "Word fermé. Les modifications enregistrées restent dans le DAL."
                )
                self.released.emit()
                LOG.info("word_native_release_notified")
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
        import win32process

        try:
            owner = win32process.GetWindowThreadProcessId(handle)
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
            self.attached_owner = owner
            self.foreign = foreign
            self.container = QWidget.createWindowContainer(foreign, self.host)
            self.container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.host_layout.addWidget(self.container)
            self.detach_action.setEnabled(True)
            status(self.message, "Word détecté — vérification du rattachement…")
            self.confirm_deadline = time.monotonic() + 5.0
            QTimer.singleShot(250, self.confirm)
        except (pywintypes.error, RuntimeError) as error:
            record_handled_exception(error, "word_open")
            if self.handle is not None and not self.detach():
                self.opening_indicator.set_activity()
                self.detach_action.setEnabled(True)
                status(self.message, "Intégration incertaine. Détachez Word.", "error")
            else:
                self.fail("Intégration Word refusée.")

    def confirm(self) -> None:
        import pywintypes
        import win32con
        import win32gui

        if self.handle is None:
            self.opening_indicator.set_activity()
            return
        try:
            if win32gui.IsChild(int(self.host.winId()), self.handle) or (
                win32gui.GetAncestor(self.handle, win32con.GA_ROOT) == int(self.window().winId())
            ):
                self.opening_indicator.set_activity()
                self.toolbar.set_badge("Original", VisualState.SUCCESS)
                status(self.message, "Word natif — DAL original.", "success")
                return
        except pywintypes.error:
            pass
        if time.monotonic() < self.confirm_deadline:
            QTimer.singleShot(250, self.confirm)
        else:
            self.opening_indicator.set_activity()
            status(
                self.message,
                "Word détecté. Si la fenêtre reste séparée, détachez-la puis réessayez.",
            )

    def detach_command(self) -> None:
        self.detach()

    def detach(
        self, *, for_minimize: bool = False, closed_document: DetachedWord | None = None
    ) -> bool:
        if self.save_in_progress:
            return False
        if self.handle is None:
            return not self.busy()
        import pywintypes
        import win32con
        import win32gui
        import win32process

        handle = self.handle
        detached: DetachedWord | None = None
        try:
            if win32gui.IsWindow(handle):
                title = win32gui.GetWindowText(handle)
                owner = win32process.GetWindowThreadProcessId(handle)
                empty_frame = (
                    closed_document is not None
                    and closed_document.handle == handle
                    and closed_document.owner == owner == self.attached_owner
                    and closed_document.path == self.path
                    and self._is_blank_word(title)
                )
                if self.path is None or not (
                    matches_word_title(title, self.path.stem) or empty_frame
                ):
                    status(self.message, "Identité de Word incertaine. Fermez Word normalement.")
                    return False
                if not empty_frame:
                    detached = DetachedWord(self.path, handle, owner)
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
        except (pywintypes.error, RuntimeError) as error:
            record_handled_exception(error, "word_detach")
            status(self.message, "Détachement refusé. Ne forcez pas la fermeture.", "error")
            return False
        self.clear_container()
        self.detached_for_close = detached
        self.detached_for_minimize = detached if for_minimize else None
        if detached and for_minimize:
            status(
                self.message,
                "Word est resté ouvert à part. "
                "Cliquez sur « Rouvrir dans Word » pour le réintégrer.",
            )
        else:
            status(self.message, "Word détaché. Enregistrez puis fermez le document dans Word.")
        if for_minimize:
            QTimer.singleShot(0, self, self.released.emit)
        else:
            self.released.emit()
        return True

    def clear_container(self) -> None:
        self.timer.stop()
        self.opening_indicator.set_activity()
        self.toolbar.set_badge("")
        if self.container is not None:
            self.host_layout.removeWidget(self.container)
            self.container.hide()
            self.container.deleteLater()
        self.container = None
        self.foreign = None
        self.handle = None
        self.attached_owner = None
        self.restore_placement = None
        self.detach_action.setEnabled(False)
        self.reopen_action.setEnabled(not self.busy() and not self.save_in_progress)

    def fail(self, message: str) -> None:
        self.timer.stop()
        self.opening_indicator.set_activity()
        status(self.message, message, "error")
        self.reopen_action.setEnabled(not self.busy() and not self.save_in_progress)
