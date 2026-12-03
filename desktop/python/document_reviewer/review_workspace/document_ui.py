from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from uuid import UUID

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
from .api import DocumentRevisionId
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
        self.revision_id: DocumentRevisionId | None = None

    def run(self) -> None:
        try:
            self.revision_id = _revision_id(self.path)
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
        except OSError:
            self.failed.emit("Le document ne peut pas être lu depuis son emplacement actuel.")


class DocumentPanel(QWidget):
    idle = Signal()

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
        self.current_path: Path | None = None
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
        self.current_path = path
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
        if enabled:
            self.idle.emit()

    def show_error(self, message: str) -> None:
        self.reader.clear()
        status(self.message, message, "error")

    def show_pdf(self, content: bytes, pagination: str) -> None:
        revision_id = self.job.revision_id if self.job is not None else None
        if revision_id is None:
            self.show_error("La révision du document n’a pas pu être identifiée.")
            return
        try:
            self.reader.show_pdf(content, Pagination(pagination), revision_id)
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
        revision_id = self.job.revision_id if self.job is not None else None
        if revision_id is None:
            self.show_error("La révision du document n’a pas pu être identifiée.")
            return
        self.preview_pending = True
        status(self.message, "Rendu Word local…")
        try:
            self.reader.show_docx(content, text, revision_id)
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


def _revision_id(path: Path) -> DocumentRevisionId:
    digest = sha256()
    with path.open("rb") as document:
        for chunk in iter(lambda: document.read(1024 * 1024), b""):
            digest.update(chunk)
    return DocumentRevisionId(UUID(bytes=digest.digest()[:16]))
