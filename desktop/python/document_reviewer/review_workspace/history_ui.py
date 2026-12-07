"""Non-blocking, local preview of a saved document's history."""

from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..design_system import ToolbarGlyph, dashboard_hint, heading, toolbar_icon
from .docx_history import HistoryEntry, read_latest_history

_Results = SimpleQueue[tuple[int, HistoryEntry | None]]


def _read_in_background(path: Path, generation: int, results: _Results) -> None:
    entry = None
    try:
        entry = read_latest_history(path)
    finally:
        results.put((generation, entry))


class _Excerpt(QLabel):
    def __init__(self) -> None:
        super().__init__()
        self._text = ""
        self.setProperty("dashboardHint", True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_excerpt(self, text: str) -> None:
        self._text = text
        self.setAccessibleName(text)
        self._update_text()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_text()

    def _update_text(self) -> None:
        text = self.fontMetrics().elidedText(
            self._text, Qt.TextElideMode.ElideRight, max(0, self.contentsRect().width())
        )
        self.setText(text)


class HistoryPreview(QWidget):
    """Only the current selection may publish a result; at most one read runs per pane."""

    def __init__(self) -> None:
        super().__init__()
        self.entry: HistoryEntry | None = None
        self.dialog: QDialog | None = None
        self._generation = 0
        self._pending: Path | None = None
        self._reading = False
        self._results: _Results = SimpleQueue()
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._receive)
        self.setProperty("reviewToolbar", True)
        self.metadata = dashboard_hint()
        self.metadata.setWordWrap(True)
        self.metadata.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.excerpt = _Excerpt()
        self.open_button = QToolButton()
        self.open_button.setProperty("reviewCommand", True)
        self.open_button.setIcon(toolbar_icon(ToolbarGlyph.NOTES))
        self.open_button.setIconSize(QSize(16, 16))
        self.open_button.setAccessibleName("Voir la dernière révision enregistrée")
        self.open_button.setToolTip("Voir la dernière révision enregistrée")
        self.open_button.setText("Voir")
        self.open_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.open_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.open_button.clicked.connect(self.show_entry)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 2, 4, 2)
        layout.setSpacing(8)
        layout.addWidget(self.metadata)
        layout.addWidget(self.excerpt, 1)
        layout.addWidget(self.open_button)
        self.hide()

    def load(self, path: Path | None) -> None:
        self._generation += 1
        self.entry = None
        self.metadata.clear()
        self.metadata.setAccessibleName("")
        self.excerpt.set_excerpt("")
        self.hide()
        if self.dialog is not None:
            self.dialog.reject()
        self._pending = path
        self._start_if_available()

    def _start_if_available(self) -> None:
        if self._reading or self._pending is None:
            return
        path, self._pending = self._pending, None
        self._reading = True
        # A file on an unavailable drive must not keep Qt or application shutdown waiting.
        worker = Thread(
            target=_read_in_background,
            args=(path, self._generation, self._results),
            name="dal-history",
            daemon=True,
        )
        try:
            worker.start()
        except RuntimeError:
            self._reading = False
            return
        self._timer.start()

    def _receive(self) -> None:
        try:
            generation, entry = self._results.get_nowait()
        except Empty:
            return
        self._timer.stop()
        self._reading = False
        if generation == self._generation:
            self.entry = entry
            if entry is not None:
                self.metadata.setText(f"{entry.version} · {entry.date_text}")
                self.metadata.setAccessibleName(
                    f"Historique : version {entry.version}, {entry.date_text}"
                )
                first_line = next(line for line in entry.object_text.splitlines() if line.strip())
                self.excerpt.set_excerpt(first_line.expandtabs(4))
                self.show()
        self._start_if_available()

    def show_entry(self) -> None:
        entry = self.entry
        if entry is None or self.dialog is not None:
            return
        dialog = QDialog(self)
        self.dialog = dialog
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle("Dernière révision du DAL")
        metadata = dashboard_hint(f"Version : {entry.version} · Date : {entry.date_text}")
        metadata.setWordWrap(True)
        body = QPlainTextEdit()
        body.setReadOnly(True)
        body.setAccessibleName("Objet de la dernière révision")
        body.setPlainText(entry.object_text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        dialog.finished.connect(self._close_entry)
        layout = QVBoxLayout(dialog)
        layout.addWidget(metadata)
        layout.addWidget(heading("Objet"))
        layout.addWidget(body, 1)
        layout.addWidget(buttons)
        dialog.resize(520, 320)
        dialog.open()

    def _close_entry(self, _result: int) -> None:
        self.dialog = None
