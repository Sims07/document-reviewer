from PySide6.QtCore import QBuffer, QIODevice, QPointF
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QPlainTextEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget

from .docx_ui import DocxPreview
from .domain import Pagination
from .ports import DocumentError


class QtDocumentReader(QWidget):
    def __init__(self, preview: DocxPreview) -> None:
        super().__init__()
        self.preview = preview
        self.pdf = QPdfDocument(self)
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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.page)
        layout.addWidget(self.tabs)
        self.page.valueChanged.connect(self.go_to_page)
        self.view.pageNavigator().currentPageChanged.connect(self.sync_page)

    def sync_page(self, index: int) -> None:
        if self.page.isEnabled() and 0 <= index < self.pdf.pageCount():
            self.page.blockSignals(True)
            self.page.setValue(index + 1)
            self.page.blockSignals(False)
            self.text.setPlainText(self.pdf.getAllText(index).text())

    def clear(self) -> None:
        self.page.setEnabled(False)
        self.preview.clear()
        self.pdf.close()
        self.buffer.close()
        self.text.clear()

    def show_pdf(self, content: bytes, pagination: Pagination) -> None:
        self.clear()
        self.buffer.setData(content)
        self.buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.pdf.load(self.buffer)
        if self.pdf.status() != QPdfDocument.Status.Ready or self.pdf.pageCount() == 0:
            self.clear()
            raise DocumentError("PDF illisible ou protégé.")
        self.tabs.setCurrentWidget(self.view)
        self.page.setRange(1, self.pdf.pageCount())
        self.page.setValue(1)
        self.page.setEnabled(True)
        self.go_to_page(1)

    def go_to_page(self, number: int) -> None:
        if self.page.isEnabled():
            index = number - 1
            if self.view.pageNavigator().currentPage() != index:
                self.view.pageNavigator().jump(index, QPointF())
            self.text.setPlainText(self.pdf.getAllText(index).text())

    def show_docx(self, content: bytes, text: str) -> None:
        self.clear()
        self.text.setPlainText(text)
        self.tabs.setCurrentWidget(self.preview)
        self.preview.show_document(content)

    def show_text(self, text: str) -> None:
        self.clear()
        self.text.setPlainText(text)
        self.tabs.setCurrentWidget(self.text)
