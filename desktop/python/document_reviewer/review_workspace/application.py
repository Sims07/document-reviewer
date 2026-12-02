from pathlib import Path
from tempfile import TemporaryDirectory

from .local_file import read_limited
from .ports import WordConverter


def export_word_pdf(source: Path, converter: WordConverter) -> bytes:
    with TemporaryDirectory(prefix="document-reviewer-") as directory:
        pdf = Path(directory) / "document.pdf"
        converter.convert(source, pdf)
        return read_limited(pdf)
