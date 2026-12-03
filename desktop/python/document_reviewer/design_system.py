"""Shared visual and interaction defaults for the desktop shell."""

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QSplitterHandle,
    QTableWidget,
    QToolButton,
    QWidget,
)

_STYLE = """
QWidget { background: #f5f7fa; color: #17243b; }
QLineEdit, QPlainTextEdit, QSpinBox, QTableView, QWebEngineView, QPdfView {
    background: white; border: 1px solid #687991; padding: 3px;
}
QPushButton { background: white; border: 1px solid #687991; border-radius: 4px;
    padding: 5px 9px; min-height: 22px; }
QToolButton { background: white; border: 1px solid #687991; border-radius: 4px;
    padding: 2px 4px; min-width: 20px; min-height: 22px; }
QToolButton:hover, QToolButton:checked { background: #e7eefb; }
QToolButton:disabled { background: #edf0f4; color: #59667b; }
QToolButton::menu-indicator { image: none; }
QPushButton:hover { background: #e7eefb; }
QPushButton:disabled { background: #edf0f4; color: #59667b; }
QToolButton:focus, QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border: 2px solid #184aa1;
}
QLabel[heading="true"] { font-weight: bold; font-size: 15px; }
QLabel[pageTitle="true"] { font-weight: bold; font-size: 20px; }
QPushButton[primary="true"] { background: #2459a6; color: white; font-weight: bold; }
QPushButton[primary="true"]:hover { background: #184581; }
QPushButton[primary="true"]:disabled { background: #edf0f4; color: #59667b; }
QTableView { alternate-background-color: #f0f4f9; selection-background-color: #2459a6;
    selection-color: white; gridline-color: #d3dae4; }
QHeaderView::section { background: #e7edf5; padding: 5px; border: 0;
    border-bottom: 1px solid #687991; font-weight: bold; }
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


def page_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("pageTitle", True)
    return label


def primary_button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setProperty("primary", True)
    return button


def document_table(table: QTableWidget) -> None:
    table.setAlternatingRowColors(True)
    table.verticalHeader().setDefaultSectionSize(32)
    table.verticalHeader().setVisible(False)
    header = table.horizontalHeader()
    header.setMinimumSectionSize(65)
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for column, width in enumerate((0, 100, 145, 105, 105, 105, 110, 150)):
        if column:
            header.resizeSection(column, width)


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


class CompactToolbar(QWidget):
    """Single-line toolbar with the same actions available in a keyboard-accessible menu."""

    def __init__(self, title: str, actions_label: str = "Autres actions") -> None:
        super().__init__()
        self.title = heading(title)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.row = QHBoxLayout(self)
        self.row.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(3)
        self.row.addWidget(self.title, 1)
        self.menu = QMenu(self)
        self.more = QToolButton()
        self.more.setText("⋯")
        self.more.setAccessibleName(actions_label)
        self.more.setToolTip(actions_label)
        self.more.setMenu(self.menu)
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.row.addWidget(self.more)
        self._actions: list[tuple[QAction, QToolButton]] = []
        self._secondary: list[QAction] = []
        self.compact = False

    def command(
        self,
        label: str,
        callback: Callable[[], None],
        symbol: str = "",
        *,
        follow_label: bool = False,
    ) -> QAction:
        action = QAction(label, self)
        action.triggered.connect(lambda: callback())
        if symbol:
            button = QToolButton()
            button.setDefaultAction(action)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.row.insertWidget(self.row.count() - 1, button)
            self._actions.append((action, button))

            def update_button() -> None:
                button.setText(action.text() if follow_label else symbol)
                button.setToolTip(action.text())
                button.setAccessibleName(action.text())

            action.changed.connect(update_button)
            update_button()
        else:
            self._secondary.append(action)
        self._fit()
        return action

    def minimumSizeHint(self) -> QSize:
        menu_size = self.more.sizeHint()
        return QSize(menu_size.width() + self.row.spacing() + 85, menu_size.height())

    def set_compact(self, compact: bool) -> None:
        self.compact = compact
        self._fit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        reserve = min(115, self.title.fontMetrics().horizontalAdvance(self.title.text()) + 6)
        available = self.width() - self.more.sizeHint().width() - reserve - self.row.spacing()
        self.menu.clear()
        for action, button in self._actions:
            width = button.sizeHint().width() + self.row.spacing()
            inline = not self.compact and available >= width
            if inline:
                available -= width
            elif button.hasFocus():
                self.more.setFocus()
            button.setVisible(inline)
            if not inline:
                self.menu.addAction(action)
        for action in self._secondary:
            self.menu.addAction(action)
