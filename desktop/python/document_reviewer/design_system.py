"""Shared visual and interaction defaults for the desktop shell."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QLabel, QSplitter, QSplitterHandle

_STYLE = """
QWidget { background: #f5f7fa; color: #17243b; }
QLineEdit, QPlainTextEdit, QSpinBox, QTableView, QWebEngineView, QPdfView {
    background: white; border: 1px solid #687991; padding: 3px;
}
QPushButton { background: white; border: 1px solid #687991; border-radius: 4px;
    padding: 5px 9px; min-height: 22px; }
QPushButton:hover { background: #e7eefb; }
QPushButton:disabled { background: #edf0f4; color: #59667b; }
QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border: 2px solid #184aa1;
}
QLabel[heading="true"] { font-weight: bold; }
QLabel[state="error"] { color: #9c2525; }
QLabel[state="success"] { color: #146040; }
QSplitter::handle { background: #687991; }
QSplitter::handle:focus { background: #184aa1; }
QProgressBar { border: 1px solid #687991; text-align: center; }
QProgressBar::chunk { background: #2756a8; }
"""


def install(app: QApplication) -> None:
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyle("Fusion")
    app.setStyleSheet(_STYLE)


def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("heading", True)
    return label


def status(label: QLabel, text: str, state: str = "") -> None:
    label.setProperty("state", state)
    label.style().unpolish(label)
    label.style().polish(label)
    label.setText(text)
    label.setAccessibleDescription(text)


class SplitterHandle(QSplitterHandle):
    def __init__(self, orientation: Qt.Orientation, parent: QSplitter) -> None:
        super().__init__(orientation, parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        name = "gauche et droite" if orientation == Qt.Orientation.Horizontal else "haut et bas"
        self.setAccessibleName(f"Séparateur, flèches {name}")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        horizontal = self.orientation() == Qt.Orientation.Horizontal
        keys = (
            (Qt.Key.Key_Left, Qt.Key.Key_Right) if horizontal else (Qt.Key.Key_Up, Qt.Key.Key_Down)
        )
        if event.key() in keys:
            position = self.x() if horizontal else self.y()
            self.moveSplitter(position + (-24 if event.key() == keys[0] else 24))
            event.accept()
        else:
            super().keyPressEvent(event)


class AccessibleSplitter(QSplitter):
    def createHandle(self) -> QSplitterHandle:
        return SplitterHandle(self.orientation(), self)


def splitter(orientation: Qt.Orientation) -> QSplitter:
    widget = AccessibleSplitter(orientation)
    widget.setChildrenCollapsible(False)
    widget.setHandleWidth(7)
    return widget
