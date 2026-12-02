from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..design_system import heading, status
from .application import export_word_pdf
from .domain import Pagination
from .local_file import read_limited
from .ports import DocumentError, DocumentReader, WordConverter


class DocumentJob(QThread):
    pdf_ready = Signal(bytes, str)
    docx_ready = Signal(bytes, str)
    failed = Signal(str)

    def __init__(
        self,
        path: Path,
        converter: WordConverter | None,
        docx_reader: Callable[[Path], tuple[bytes, str]],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.path = path
        self.converter = converter
        self.docx_reader = docx_reader

    def run(self) -> None:
        try:
            if self.path.suffix.lower() == ".pdf":
                self.pdf_ready.emit(read_limited(self.path), Pagination.SOURCE_PDF.value)
            elif self.converter is not None:
                self.pdf_ready.emit(
                    export_word_pdf(self.path, self.converter), Pagination.WORD_EXPORT.value
                )
            else:
                self.docx_ready.emit(*self.docx_reader(self.path))
        except DocumentError as error:
            self.failed.emit(str(error))


class DocumentPanel(QWidget):
    def __init__(
        self,
        converter: WordConverter,
        docx_reader: Callable[[Path], tuple[bytes, str]],
        reader: DocumentReader,
        reader_widget: QWidget,
    ) -> None:
        super().__init__()
        self.converter = converter
        self.docx_reader = docx_reader
        self.reader = reader
        self.job: DocumentJob | None = None
        self.preview_pending = False
        self.message = QLabel("Ouvrez un fichier PDF ou DOCX.")
        self.message.setWordWrap(True)
        self.open_button = QPushButton("Ouvrir un document…")
        self.word_export = QCheckBox("Exporter en PDF avec Word Desktop (optionnel)")
        layout = QVBoxLayout(self)
        layout.addWidget(heading("Document"))
        controls = QHBoxLayout()
        controls.addWidget(self.open_button)
        controls.addStretch()
        layout.addLayout(controls)
        layout.addWidget(self.word_export)
        layout.addWidget(reader_widget, 1)
        layout.addWidget(self.message)
        self.open_button.clicked.connect(self.open_document)

    def open_document(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "Ouvrir un document", filter="Documents (*.docx *.pdf)"
        )
        if name:
            self.load(Path(name), self.word_export.isChecked())

    def load(self, path: Path, convert: bool) -> None:
        if (
            self.job is not None
            or self.preview_pending
            or path.suffix.lower() not in {".docx", ".pdf"}
        ):
            return
        self.open_button.setEnabled(False)
        self.word_export.setEnabled(False)
        status(self.message, "Ouverture du document…")
        job = DocumentJob(path, self.converter if convert else None, self.docx_reader, self)
        self.job = job
        job.pdf_ready.connect(self.show_pdf)
        job.docx_ready.connect(self.show_docx)
        job.failed.connect(self.show_error)
        job.finished.connect(self.finish)
        job.finished.connect(job.deleteLater)
        job.start()

    def finish(self) -> None:
        self.job = None
        self.enable_controls()

    def enable_controls(self) -> None:
        enabled = self.job is None and not self.preview_pending
        self.open_button.setEnabled(enabled)
        self.word_export.setEnabled(enabled)

    def show_error(self, message: str) -> None:
        self.reader.clear()
        status(self.message, message, "error")

    def show_pdf(self, content: bytes, pagination: str) -> None:
        try:
            self.reader.show_pdf(content, Pagination(pagination))
        except DocumentError as error:
            self.show_error(str(error))
            return
        message = (
            "Pagination de l’export Word local."
            if pagination == Pagination.WORD_EXPORT
            else "Pagination du PDF source."
        )
        status(self.message, message, "success")

    def show_docx(self, content: bytes, text: str) -> None:
        self.preview_pending = True
        status(self.message, "Rendu Word local…")
        try:
            self.reader.show_docx(content, text)
        except DocumentError as error:
            self.preview_pending = False
            self.show_error(str(error))
            self.enable_controls()

    def preview_finished(self, success: bool) -> None:
        self.preview_pending = False
        if success:
            status(self.message, "Aperçu Word local — pagination indicative.", "success")
        else:
            status(self.message, "Aperçu Word indisponible. Réessayer ou utiliser le PDF.", "error")
        self.enable_controls()
