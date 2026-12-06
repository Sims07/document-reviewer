"""Shared visual and interaction defaults for the desktop shell."""

from collections.abc import Callable
from enum import StrEnum
from functools import lru_cache

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QEvent,
    QIODevice,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QFont,
    QIcon,
    QKeyEvent,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QResizeEvent,
    QTextLayout,
    QTextOption,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QSplitterHandle,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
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
QLabel[pageTitle="true"] { font-weight: bold; font-size: 24px; }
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
QFrame[dashboardSurface="true"] {
    background: #ffffff; border: 1px solid #d5deea; border-radius: 10px;
}
QFrame[dashboardSurface="true"] QLabel { background: transparent; }
QLabel[dashboardHint="true"] { color: #475b73; }
QLabel[metricValue="true"] { font-size: 22px; font-weight: bold; }
QLabel[metricCaption="true"] { font-weight: bold; }
QComboBox[dashboardControl="true"], QLineEdit[dashboardControl="true"] {
    background: white; border: 1px solid #687991; border-radius: 6px;
    min-height: 28px; padding: 2px 8px;
}
QComboBox[dashboardControl="true"]::drop-down { width: 22px; }
QComboBox[dashboardControl="true"]:focus, QLineEdit[dashboardControl="true"]:focus {
    border: 2px solid #184aa1; padding-left: 7px;
}
QTableWidget[dashboardTable="true"] {
    background: white; border: 1px solid #d5deea; border-radius: 8px;
    padding: 0; alternate-background-color: #f5f8fc;
    selection-background-color: #dceaff; selection-color: #14213a;
}
QTableWidget[dashboardTable="true"]::item { padding: 6px 8px; }
QTableWidget[dashboardTable="true"] QHeaderView::section {
    background: #eaf0f8; padding: 8px; border-bottom: 1px solid #d5deea;
}
QListWidget[readingList="true"] {
    background: white; border: 1px solid #d5deea; border-radius: 8px;
    alternate-background-color: #f5f8fc; selection-background-color: #dceaff;
    selection-color: #14213a;
}
QListWidget[readingList="true"]:focus { border-color: #184aa1; }
QProgressBar[dashboardProgress="true"] {
    background: #e5ecf6; border: 0; border-radius: 4px; min-height: 7px; max-height: 7px;
}
QProgressBar[dashboardProgress="true"]::chunk { background: #2459a6; border-radius: 4px; }
QLabel[reviewTitle="true"] { font-size: 19px; font-weight: bold; }
QSplitter[reviewSplitter="true"]::handle { background: #d3deec; }
QSplitter[reviewSplitter="true"]::handle:hover { background: #a4b9d5; }
QSplitter[reviewSplitter="true"]::handle:focus { background: #184aa1; }
QWidget[reviewPane="true"] { background: white; }
QWidget[reviewToolbar="true"] { background: #f1f5fa; border-radius: 6px; }
QWidget[reviewToolbar="true"] QLabel { background: transparent; }
QToolButton[reviewCommand="true"] {
    background: transparent; border: 1px solid transparent; border-radius: 6px;
    min-width: 24px; min-height: 24px; padding: 2px 4px;
}
QToolButton[reviewCommand="true"]:hover, QToolButton[reviewCommand="true"]:checked {
    background: #e0eafb; color: #17243b;
}
QToolButton[reviewCommand="true"]:focus { border: 1px solid #184aa1; }
QToolButton[reviewCommand="true"]:disabled { background: transparent; color: #657187; }
QToolButton[reviewAccent="true"] {
    background: #e3edff; color: #184581; font-weight: bold; padding: 2px 7px;
}
QToolButton[reviewAccent="true"]:hover { background: #d3e2f9; }
QDialog[operationCover="true"] { background: #f5f7fa; }
QProgressBar[activityIndicator="true"] {
    background: #e5ecf6; border: 0; border-radius: 4px; min-height: 7px; max-height: 7px;
}
QProgressBar[activityIndicator="true"]::chunk { background: #2459a6; border-radius: 4px; }
QLabel[reviewFeedback="true"] { color: #475b73; background: #f1f5fa; padding: 3px 8px; }
QLabel[reviewFeedback="true"][state="error"] { color: #8b3229; background: #fce9e5; }
QLabel[reviewFeedback="true"][state="success"] { color: #125b40; background: #e0f3e8; }
"""


# Embedded so an older Windows updater can install the archive unchanged.
_APP_ICON_SVG = b"""
<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
  <rect x="2" y="2" width="60" height="60" rx="14" fill="#2459a6"/>
  <path d="M19 11h20l10 10v27a5 5 0 0 1-5 5H19a5 5 0 0 1-5-5V16a5 5 0 0 1 5-5Z" fill="#fff"/>
  <path d="M39 11v9a2 2 0 0 0 2 2h8Z" fill="#b9d1f6"/>
  <path d="M22 27h16M22 35h9M22 43h5" fill="none"
    stroke="#2459a6" stroke-width="3.5" stroke-linecap="round"/>
  <circle cx="45" cy="45" r="13" fill="#146040" stroke="#2459a6" stroke-width="2"/>
  <path d="m39.5 45 4 4 7-8" fill="none"
    stroke="#fff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


def application_icon() -> QIcon:
    renderer = QSvgRenderer(QByteArray(_APP_ICON_SVG))
    icon = QIcon()
    if not renderer.isValid():
        return icon
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QPainter(pixmap) as painter:
            renderer.render(painter)
        icon.addPixmap(pixmap)
    return icon


def shortcut_icon_bytes(icon: QIcon) -> bytes:
    """Encode the same icon that is already installed on the application window."""
    buffer = QBuffer()
    pixmap = icon.pixmap(256, 256)
    if (
        pixmap.isNull()
        or not buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        or not pixmap.save(buffer, "ICO")
    ):
        raise ValueError("Impossible de préparer l’icône du raccourci.")
    return bytes(buffer.data().data())


def install(app: QApplication) -> None:
    app.setWindowIcon(application_icon())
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


class VisualState(StrEnum):
    PENDING = "pending"
    PROGRESS = "progress"
    SUCCESS = "success"
    WARNING = "warning"


_STATE_COLORS = {
    VisualState.PENDING: ("#3a506b", "#e7edf5"),
    VisualState.PROGRESS: ("#204f92", "#e3eeff"),
    VisualState.SUCCESS: ("#125b40", "#e0f3e8"),
    VisualState.WARNING: ("#8b3229", "#fce9e5"),
}
_CELL_STATE = Qt.ItemDataRole.UserRole.value + 1


def _draw_state(painter: QPainter, x: float, y: float, state: VisualState) -> None:
    fg, _ = _STATE_COLORS[state]
    painter.save()
    painter.translate(x, y)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(fg), 1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QRectF(1.7, 1.7, 12.6, 12.6))
    if state is VisualState.PROGRESS:
        painter.drawLine(QPointF(8, 4.7), QPointF(8, 8))
        painter.drawLine(QPointF(8, 8), QPointF(10.7, 9.5))
    elif state is VisualState.SUCCESS:
        painter.drawLine(QPointF(4.7, 8), QPointF(7, 10.1))
        painter.drawLine(QPointF(7, 10.1), QPointF(11.5, 5.5))
    elif state is VisualState.WARNING:
        painter.drawLine(QPointF(8, 4.8), QPointF(8, 8.5))
        painter.drawPoint(QPointF(8, 11))
    painter.restore()


def dashboard_surface() -> QFrame:
    surface = QFrame()
    surface.setProperty("dashboardSurface", True)
    return surface


def dashboard_hint(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setProperty("dashboardHint", True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class StatusMetric(QFrame):
    def __init__(self, caption: str, state: VisualState) -> None:
        super().__init__()
        self.setProperty("dashboardSurface", True)
        self.caption = caption
        glyph = QLabel()
        glyph.setFixedSize(16, 16)
        ratio = glyph.devicePixelRatioF()
        icon = QPixmap(round(16 * ratio), round(16 * ratio))
        icon.setDevicePixelRatio(ratio)
        icon.fill(Qt.GlobalColor.transparent)
        painter = QPainter(icon)
        _draw_state(painter, 0, 0, state)
        painter.end()
        glyph.setPixmap(icon)
        title = QLabel(caption)
        title.setProperty("metricCaption", True)
        self.value = QLabel()
        self.value.setProperty("metricValue", True)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        top.addWidget(glyph)
        top.addWidget(title, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(0)
        layout.addLayout(top)
        layout.addWidget(self.value)
        self.set_count(0)

    def set_count(self, count: int) -> None:
        self.value.setText(str(count))
        self.value.setAccessibleName(f"{self.caption} : {count} DAL")


def set_cell_state(item: QTableWidgetItem, state: VisualState) -> None:
    item.setData(_CELL_STATE, state.value)
    item.setData(Qt.ItemDataRole.AccessibleTextRole, item.text())


class _StatusCellDelegate(QStyledItemDelegate):
    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        value = index.data(_CELL_STATE)
        if value is None:
            super().paint(painter, option, index)
            return
        state = VisualState(value)
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        bounds = QRectF(cell.rect)
        # Native selection and focus are drawn first. The same readable badge
        # then sits inside the row, including when a keyboard user selects it.
        label = cell.text
        cell.text = ""
        style = cell.widget.style() if cell.widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
        width = bounds.width() - 12
        if width < 24:
            return
        painter.save()
        painter.setClipRect(bounds)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(cell.font)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        text = metrics.elidedText(label, Qt.TextElideMode.ElideRight, max(0, int(width - 30)))
        pill_width = metrics.horizontalAdvance(text) + 30
        pill = QRectF(bounds.x() + 6, bounds.center().y() - 11, pill_width, 22)
        fg, bg = _STATE_COLORS[state]
        painter.setBrush(QColor(bg))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(pill, 11, 11)
        _draw_state(painter, pill.x() + 5, pill.y() + 3, state)
        painter.setPen(QColor(fg))
        painter.drawText(
            pill.adjusted(24, 0, -6, 0),
            (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter).value,
            text,
        )
        painter.restore()


_READING_META = Qt.ItemDataRole.UserRole.value + 1
_READING_STATE = Qt.ItemDataRole.UserRole.value + 2


class _ReadingItemDelegate(QStyledItemDelegate):
    """Plain-text rows with semantic metadata and native selection/focus."""

    @staticmethod
    def _meta_font(font: QFont) -> QFont:
        meta_font = QFont(font)
        meta_font.setPointSizeF(max(8.0, font.pointSizeF() - 0.5))
        meta_font.setWeight(QFont.Weight.DemiBold)
        return meta_font

    @staticmethod
    def _layout(text: str, font: QFont, width: float) -> tuple[QTextLayout, float]:
        layout = QTextLayout(text.replace("\n", "\u2028"), font)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        height = 0.0
        while (line := layout.createLine()).isValid():
            line.setLineWidth(max(1, width))
            line.setPosition(QPointF(0, height))
            height += line.height()
        layout.endLayout()
        return layout, height

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        view = self.parent()
        if not isinstance(view, QListWidget):
            return super().sizeHint(option, index)
        width = max(80, view.viewport().width() - 24)
        meta = str(index.data(_READING_META) or "")
        body = str(index.data() or "")
        _, body_height = self._layout(body, option.font, width)
        _, meta_height = self._layout(meta, self._meta_font(option.font), width)
        return QSize(width, int(body_height + meta_height + 27))

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        body, cell.text = cell.text, ""
        style = cell.widget.style() if cell.widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
        painter.save()
        painter.setClipRect(cell.rect)
        area = QRectF(cell.rect).adjusted(12, 10, -12, -10)
        state = VisualState(index.data(_READING_STATE) or VisualState.PENDING)
        metadata = str(index.data(_READING_META) or "")
        meta_layout, meta_height = self._layout(metadata, self._meta_font(cell.font), area.width())
        painter.setPen(QColor(_STATE_COLORS[state][0]))
        meta_layout.draw(painter, area.topLeft())
        body_layout, _ = self._layout(body, cell.font, area.width())
        painter.setPen(cell.palette.color(QPalette.ColorRole.Text))
        body_layout.draw(painter, area.topLeft() + QPointF(0, meta_height + 5))
        painter.restore()


class ReadingList(QListWidget):
    """Text-first, resizable and keyboard-accessible reading list."""

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("readingList", True)
        self.setAlternatingRowColors(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setItemDelegate(_ReadingItemDelegate(self))
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            # Native QListView does not invalidate cached row positions on a
            # horizontal resize when only its delegate knows the new height.
            self.scheduleDelayedItemsLayout()

    def append_reading(
        self, body: str, metadata: str, state: VisualState = VisualState.PENDING
    ) -> QListWidgetItem:
        item = QListWidgetItem(body)
        item.setData(_READING_META, metadata)
        item.setData(_READING_STATE, state.value)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{metadata} : {body}")
        self.addItem(item)
        return item


class DocumentTable(QTableWidget):
    """Keep the document name readable before exposing secondary columns."""

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        header = self.horizontalHeader()
        secondary = sum(self.columnWidth(i) for i in range(1, self.columnCount()))
        name_minimum = max(174, self.fontMetrics().averageCharWidth() * 25)
        if self.viewport().width() - secondary < name_minimum:
            if header.sectionResizeMode(0) == QHeaderView.ResizeMode.Stretch:
                header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
            if self.columnWidth(0) < name_minimum:
                header.resizeSection(0, name_minimum)
        elif header.sectionResizeMode(0) != QHeaderView.ResizeMode.Stretch:
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)


def document_table(table: QTableWidget) -> None:
    table.setProperty("dashboardTable", True)
    table.setItemDelegate(_StatusCellDelegate(table))
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setDefaultSectionSize(39)
    table.verticalHeader().setVisible(False)
    header = table.horizontalHeader()
    header.setMinimumSectionSize(65)
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    # Status is the next visible column; logical indices remain stable.
    header.moveSection(header.visualIndex(3), 1)
    for column, width in enumerate((0, 110, 125, 106, 100, 100, 86, 136)):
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


def splitter(orientation: Qt.Orientation, *, review: bool = False) -> QSplitter:
    widget = AccessibleSplitter(orientation)
    widget.setProperty("reviewSplitter", review)
    widget.setChildrenCollapsible(False)
    widget.setHandleWidth(7)
    return widget


class ToolbarGlyph(StrEnum):
    MORE = "more"
    BACK = "back"
    PREVIOUS = "previous"
    NEXT = "next"
    ADDRESS = "address"
    RELOAD = "reload"
    EXPAND = "expand"
    DETACH = "detach"
    BOOKMARK = "bookmark"
    NOTES = "notes"
    DONE = "done"
    ADD = "add"
    EXPORT = "export"


_GLYPH_PATHS = {
    ToolbarGlyph.MORE: "M3 8h.1 M8 8h.1 M13 8h.1",
    ToolbarGlyph.BACK: "M7 3 2 8l5 5 M2 8h12",
    ToolbarGlyph.PREVIOUS: "M10 3 5 8l5 5",
    ToolbarGlyph.NEXT: "m6 3 5 5-5 5",
    ToolbarGlyph.ADDRESS: "m6 10 4-4 M5 12l-1 1a2.1 2.1 0 0 1-3-3l3-3"
    " M11 4l1-1a2.1 2.1 0 0 1 3 3l-3 3",
    ToolbarGlyph.RELOAD: "M13 6a5.4 5.4 0 1 0 .1 4.1 M13 2.5V6H9.5",
    ToolbarGlyph.EXPAND: "M2 6V2h4 M10 2h4v4 M14 10v4h-4 M6 14H2v-4",
    ToolbarGlyph.DETACH: "M8 3H3v10h10V8 M9 2h5v5 M14 2 7 9",
    ToolbarGlyph.BOOKMARK: "M4 2h8v12l-4-3-4 3z",
    ToolbarGlyph.NOTES: "M2 3h12v8H7l-4 3v-3H2z M5 6h6 M5 8h4",
    ToolbarGlyph.DONE: "m3 8 3 3 7-7",
    ToolbarGlyph.ADD: "M8 3v10 M3 8h10",
    ToolbarGlyph.EXPORT: "M8 2v9 m-3-3 3 3 3-3 M3 12v2h10v-2",
}


@lru_cache(maxsize=32)
def toolbar_icon(glyph: ToolbarGlyph) -> QIcon:
    icon = QIcon()
    for mode, color in ((QIcon.Mode.Normal, "#2a4262"), (QIcon.Mode.Disabled, "#657187")):
        path = _GLYPH_PATHS[glyph]
        stroke = "2.6" if glyph is ToolbarGlyph.MORE else "1.65"
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{stroke}" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        )
        renderer = QSvgRenderer(QByteArray(svg.encode("ascii")))
        for ratio in (1, 2):
            pixmap = QPixmap(16 * ratio, 16 * ratio)
            pixmap.fill(Qt.GlobalColor.transparent)
            pixmap.setDevicePixelRatio(ratio)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            icon.addPixmap(pixmap, mode)
    return icon


class ReviewFeedback(QLabel):
    """Deduplicate routine messages already shown by the toolbar badge."""

    def __init__(self, text: str, *, quiet: frozenset[str] = frozenset()) -> None:
        super().__init__()
        self.quiet = quiet
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setProperty("reviewFeedback", True)
        self.setText(text)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setToolTip(text)
        self.setVisible(bool(text) and text not in self.quiet)


class CompactToolbar(QWidget):
    """Single-line toolbar with the same actions available in a keyboard-accessible menu."""

    def __init__(
        self,
        title: str,
        actions_label: str = "Autres actions",
        *,
        review: bool = False,
        hide_empty_menu: bool = False,
    ) -> None:
        super().__init__()
        self.review = review
        self.hide_empty_menu = hide_empty_menu
        self.setProperty("reviewToolbar", review)
        self.title = heading(title)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.row = QHBoxLayout(self)
        self.row.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(3)
        self.badge = QLabel(self)
        self.badge.setTextFormat(Qt.TextFormat.PlainText)
        self.badge.hide()
        if review:
            self.title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            self.row.setContentsMargins(8, 2, 4, 2)
            leading = QHBoxLayout()
            leading.setSpacing(6)
            leading.addWidget(self.title)
            leading.addWidget(self.badge, alignment=Qt.AlignmentFlag.AlignVCenter)
            leading.addStretch(1)
            self.row.addLayout(leading, 1)
        else:
            self.row.addWidget(self.title, 1)
        self.menu = QMenu(self)
        self.more = QToolButton()
        self.more.setText("⋯")
        if review:
            self.more.setProperty("reviewCommand", True)
            self.more.setIcon(toolbar_icon(ToolbarGlyph.MORE))
            self.more.setIconSize(QSize(16, 16))
            self.more.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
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
        glyph: ToolbarGlyph | None = None,
        emphasis: bool = False,
        tooltip: str | None = None,
    ) -> QAction:
        action = QAction(label, self)
        action.triggered.connect(lambda: callback())
        if glyph is not None:
            action.setIcon(toolbar_icon(glyph))
        if symbol or glyph is not None:
            button = QToolButton()
            button.setDefaultAction(action)
            if self.review:
                button.setProperty("reviewCommand", True)
                button.setProperty("reviewAccent", emphasis)
                button.setIconSize(QSize(16, 16))
            button.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonTextOnly
                if glyph is None
                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
                if symbol or follow_label
                else Qt.ToolButtonStyle.ToolButtonIconOnly
            )
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.row.insertWidget(self.row.count() - 1, button)
            self._actions.append((action, button))

            def update_button() -> None:
                button.setText(action.text() if follow_label else symbol)
                button.setToolTip(tooltip or action.text())
                button.setAccessibleName(action.text())

            action.changed.connect(update_button)
            update_button()
        else:
            self._secondary.append(action)
        if self.hide_empty_menu:
            action.changed.connect(self._fit)
        self._fit()
        return action

    def minimumSizeHint(self) -> QSize:
        menu_size = self.more.sizeHint()
        return QSize(menu_size.width() + self.row.spacing() + 85, menu_size.height())

    def set_badge(self, label: str, tone: VisualState = VisualState.PENDING) -> None:
        if self.badge.text() == label and self.badge.property("tone") == tone.value:
            return
        foreground, background = _STATE_COLORS[tone]
        self.badge.setProperty("tone", tone.value)
        self.badge.setText(label)
        self.badge.setStyleSheet(
            f"background: {background}; color: {foreground}; "
            "border-radius: 8px; padding: 2px 6px; font-size: 11px;"
        )
        self.badge.setVisible(self.review and bool(label))
        self._fit()

    def set_compact(self, compact: bool) -> None:
        self.compact = compact
        self._fit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        reserve = min(115, self.title.fontMetrics().horizontalAdvance(self.title.text()) + 6)
        if self.review:
            if not self.badge.isHidden():
                reserve += self.badge.sizeHint().width() + 6
            reserve += self.row.contentsMargins().left() + self.row.contentsMargins().right()
        available = self.width() - self.more.sizeHint().width() - reserve - self.row.spacing()
        self.menu.clear()
        for action, button in self._actions:
            if not action.isVisible():
                button.hide()
                continue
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
            if action.isVisible():
                self.menu.addAction(action)
        if self.hide_empty_menu:
            self.more.setVisible(not self.menu.isEmpty())


class ActivityIndicator(QProgressBar):
    """Indeterminate progress: visible only while its operation is pending."""

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("activityIndicator", True)
        self.setRange(0, 0)
        self.setTextVisible(False)
        self.hide()

    def set_activity(self, text: str = "") -> None:
        self.setAccessibleName(text)
        self.setVisible(bool(text))


class OperationCover(QDialog):
    """Window-local progress cover above native child windows such as embedded Word."""

    def __init__(self, owner: QWidget) -> None:
        # A regular QWidget overlay cannot cover a createWindowContainer() sibling.
        super().__init__(owner, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.owner = owner
        self.setProperty("operationCover", True)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.title = heading("")
        self.title.setWordWrap(True)
        self.title.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.detail = dashboard_hint()
        self.detail.setWordWrap(True)
        self.indicator = ActivityIndicator()
        card = dashboard_surface()
        card.setMaximumWidth(420)
        panel = QVBoxLayout(card)
        panel.setContentsMargins(24, 20, 24, 20)
        panel.setSpacing(10)
        panel.addWidget(self.title)
        panel.addWidget(self.detail)
        panel.addWidget(self.indicator)
        layout = QVBoxLayout(self)
        layout.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)
        owner.installEventFilter(self)

    def start(self, title: str, detail: str) -> None:
        self.setWindowTitle(title)
        self.setAccessibleName(title)
        self.title.setText(title)
        self.set_detail(detail)
        self.indicator.set_activity(title)
        self._place()
        self.show()
        self.raise_()
        self.title.setFocus()

    def set_detail(self, detail: str) -> None:
        self.detail.setText(detail)
        self.title.setAccessibleDescription(detail)

    def end(self) -> None:
        self.hide()
        self.indicator.set_activity()

    def reject(self) -> None:
        # The operation owns the lifetime; Escape cannot dismiss the cover.
        return

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (
            watched is self.owner
            and self.isVisible()
            and event.type() in (QEvent.Type.Move, QEvent.Type.Resize)
        ):
            self._place()
        return super().eventFilter(watched, event)

    def _place(self) -> None:
        self.setGeometry(QRect(self.owner.mapToGlobal(QPoint()), self.owner.size()))
