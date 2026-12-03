from PySide6.QtCore import QBuffer, QIODevice, QPointF, Signal
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QPlainTextEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget

from .api import DocumentLocation, DocumentRevisionId
from .docx_ui import DocxPreview
from .domain import Pagination
from .ports import DocumentError


class QtDocumentReader(QWidget):
    revision_changed = Signal(object)

    def __init__(self, preview: DocxPreview) -> None:
        super().__init__()
        self.preview = preview
        self.pdf = QPdfDocument(self)
        self.revision_id: DocumentRevisionId | None = None
        self.pagination: Pagination | None = None
        self.buffer = QBuffer(self)
        self.view = QPdfView()
        self.view.setDocument(self.pdf)
        self.view.setPageMode(QPdfView.PageMode.SinglePage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitInView)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setAccessibleName("Texte sélectionnable du document")
        self.tabs = QTabWidget()
        self.tabs.addTab(self.preview, "Word")
        self.tabs.addTab(self.view, "PDF")
        self.tabs.addTab(self.text, "Texte")
        self.page = QSpinBox()
        self.page.setAccessibleName("Numéro de page")
        self.page.setPrefix("Page ")
        self.page.setEnabled(False)
        self.tabs.setCornerWidget(self.page)
        self.page.hide()
        self.text_point_size = self.text.font().pointSizeF()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabs)
        self.page.valueChanged.connect(self.go_to_page)
        self.view.pageNavigator().currentPageChanged.connect(self.sync_page)

    def set_zoom(self, percent: int) -> None:
        factor = (percent or 100) / 100
        self.preview.view.setZoomFactor(factor)
        if percent:
            self.view.setZoomMode(QPdfView.ZoomMode.Custom)
            self.view.setZoomFactor(factor)
        else:
            self.view.setZoomMode(QPdfView.ZoomMode.FitInView)
        font = self.text.font()
        if self.text_point_size > 0:
            font.setPointSizeF(self.text_point_size * factor)
            self.text.setFont(font)

    def reading_position(self) -> tuple[str, int] | None:
        if self.page.isEnabled():
            return "pdf", self.page.value()
        if self.tabs.currentWidget() is self.text:
            return "text", self.text.verticalScrollBar().value()
        return None

    def restore_reading_position(self, mode: str, value: int) -> None:
        if mode == "pdf" and self.page.isEnabled() and 1 <= value <= self.page.maximum():
            self.go_to_page(value)
        elif mode == "text" and not self.page.isEnabled() and value >= 0:
            self.tabs.setCurrentWidget(self.text)
            scroll = self.text.verticalScrollBar()
            scroll.setValue(min(value, scroll.maximum()))

    def sync_page(self, index: int) -> None:
        if self.page.isEnabled() and 0 <= index < self.pdf.pageCount():
            self.page.blockSignals(True)
            self.page.setValue(index + 1)
            self.page.blockSignals(False)
            self.text.setPlainText(self.pdf.getAllText(index).text())

    def clear(self) -> None:
        had_revision = self.revision_id is not None
        self.revision_id = None
        self.pagination = None
        self.page.setEnabled(False)
        self.page.hide()
        self.preview.clear()
        self.pdf.close()
        self.buffer.close()
        self.text.clear()
        if had_revision:
            self.revision_changed.emit(None)

    def show_pdf(
        self,
        content: bytes,
        pagination: Pagination,
        revision_id: DocumentRevisionId | None = None,
    ) -> None:
        self.clear()
        self.buffer.setData(content)
        self.buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.pdf.load(self.buffer)
        if self.pdf.status() != QPdfDocument.Status.Ready or self.pdf.pageCount() == 0:
            self.clear()
            raise DocumentError("PDF illisible ou protégé.")
        self.tabs.setCurrentWidget(self.view)
        self.revision_id = revision_id
        self.pagination = pagination
        self.revision_changed.emit(revision_id)
        self.page.setRange(1, self.pdf.pageCount())
        self.page.setValue(1)
        self.page.setEnabled(True)
        self.page.show()
        self.go_to_page(1)

    def go_to_page(self, number: int) -> None:
        if self.page.isEnabled():
            index = number - 1
            if self.view.pageNavigator().currentPage() != index:
                self.view.pageNavigator().jump(index, QPointF())
            self.text.setPlainText(self.pdf.getAllText(index).text())

    def show_docx(
        self,
        content: bytes,
        text: str,
        revision_id: DocumentRevisionId | None = None,
    ) -> None:
        self.clear()
        self.text.setPlainText(text)
        self.revision_id = revision_id
        self.pagination = None
        self.revision_changed.emit(revision_id)
        self.tabs.setCurrentWidget(self.preview)
        self.preview.show_document(content)

    def show_text(self, text: str, revision_id: DocumentRevisionId | None = None) -> None:
        self.clear()
        self.revision_id = revision_id
        self.text.setPlainText(text)
        self.revision_changed.emit(revision_id)
        self.tabs.setCurrentWidget(self.text)

    def selected_text_and_location(
        self,
    ) -> tuple[str, DocumentLocation | None, int | None, int | None] | None:
        if self.revision_id is None:
            return None
        cursor = self.text.textCursor()
        if not cursor.hasSelection():
            return None
        excerpt = cursor.selectedText().replace("\u2029", "\n")
        start = cursor.selectionStart()
        length = cursor.selectionEnd() - start
        location = (
            DocumentLocation(
                revision_id=self.revision_id,
                pagination=self.pagination,
                page=self.page.value(),
                start=start,
                length=length,
            )
            if self.page.isEnabled() and self.pagination is not None
            else None
        )
        return (
            excerpt,
            location,
            start if location is None else None,
            self.page.value() if location else None,
        )

    def navigate_to(self, location: DocumentLocation | None, logical_position: int | None) -> bool:
        if self.revision_id is None:
            return False
        if location is not None:
            if location.revision_id != self.revision_id or not self.page.isEnabled():
                return False
            if location.page > self.pdf.pageCount():
                return False
            self.page.setValue(location.page)
            start = location.start
            length = location.length
        else:
            if logical_position is None:
                return False
            start = logical_position
            length = 0
        if start is not None:
            cursor = self.text.textCursor()
            cursor.setPosition(start)
            if length is not None:
                cursor.setPosition(start + length, cursor.MoveMode.KeepAnchor)
            self.text.setTextCursor(cursor)
        self.tabs.setCurrentWidget(self.text)
        return True
