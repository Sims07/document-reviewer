from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QLabel, QMainWindow

from .design_system import splitter, status
from .review_workspace.adapters import WordComConverter, read_docx_preview
from .review_workspace.browser import create_browser
from .review_workspace.document_ui import DocumentPanel
from .review_workspace.docx_ui import DocxPreview
from .review_workspace.pdf_ui import QtDocumentReader
from .review_workspace.source_ui import SourcePanel


class Workspace(QMainWindow):
    def __init__(self, profiles: QObject) -> None:
        super().__init__()
        self.setWindowTitle("Document Reviewer")
        self.resize(1440, 900)
        preview = DocxPreview(profiles)
        reader = QtDocumentReader(preview)
        self.document = DocumentPanel(WordComConverter(), read_docx_preview, reader, reader)
        preview.finished.connect(self.document.preview_finished)
        horizontal = splitter(Qt.Orientation.Horizontal)
        vertical = splitter(Qt.Orientation.Vertical)
        horizontal.addWidget(self.document)
        horizontal.addWidget(vertical)
        for name in ("MegaOPEX", "Confluence"):
            view, page, policy = create_browser(profiles)
            panel = SourcePanel(name, view, policy.add)
            page.blocked.connect(panel.navigation_blocked)
            vertical.addWidget(panel)
        horizontal.setSizes([650, 790])
        vertical.setSizes([450, 450])
        self.setCentralWidget(horizontal)
        self.message = QLabel()
        self.statusBar().addWidget(self.message)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.document.job is not None:
            status(self.message, "Attendez la fin de l’ouverture du document.", "error")
            event.ignore()
        else:
            super().closeEvent(event)
