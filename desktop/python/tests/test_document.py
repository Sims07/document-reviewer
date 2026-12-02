from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import pytest

from document_reviewer.review_workspace.adapters import (
    read_docx_preview,
    read_docx_text,
    validate_word_input,
)
from document_reviewer.review_workspace.api import DocumentLocation, DocumentRevisionId, Pagination
from document_reviewer.review_workspace.application import export_word_pdf
from document_reviewer.review_workspace.ports import DocumentError
from tests.fixtures import synthetic_docx


def test_docx_local_text(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "synthetic.docx")
    before = source.read_bytes()
    validate_word_input(before)
    assert read_docx_text(source) == "DAL synthétique"
    assert source.read_bytes() == before


def test_word_input_rejects_external_resources(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "synthetic.docx")
    with ZipFile(source, "a") as archive:
        archive.writestr(
            "word/_rels/document.xml.rels",
            '<Relationships><Relationship TargetMode="External" '
            'Target="https://example.invalid/reference"/></Relationships>',
        )
    with pytest.raises(DocumentError, match="liens externes"):
        validate_word_input(source.read_bytes())
    assert read_docx_text(source) == "DAL synthétique"
    assert read_docx_preview(source)[0] == source.read_bytes()


def test_invalid_docx(tmp_path: Path) -> None:
    source = tmp_path / "invalid.docx"
    source.write_text("invalid", encoding="utf-8")
    with pytest.raises(DocumentError, match="illisible"):
        read_docx_text(source)


@pytest.mark.parametrize("fail", [False, True])
def test_export_cleans_up_temporary_directory(tmp_path: Path, fail: bool) -> None:
    paths = []

    class Converter:
        def convert(self, source: Path, destination: Path) -> None:
            paths.append(destination.parent)
            destination.write_bytes(b"synthetic pdf")
            if fail:
                raise DocumentError("Conversion indisponible")

    source = synthetic_docx(tmp_path / "synthetic.docx")
    if fail:
        with pytest.raises(DocumentError, match="Conversion indisponible"):
            export_word_pdf(source, Converter())
    else:
        assert export_word_pdf(source, Converter()) == b"synthetic pdf"
    assert len(paths) == 1 and not paths[0].exists()


@pytest.mark.parametrize(
    "page,start,length", [(0, None, None), (1, 0, None), (1, -1, 1), (1, 0, 0)]
)
def test_invalid_location(page: int, start: int | None, length: int | None) -> None:
    with pytest.raises(ValueError):
        DocumentLocation(DocumentRevisionId(uuid4()), Pagination.SOURCE_PDF, page, start, length)


def test_location_is_one_based() -> None:
    location = DocumentLocation(DocumentRevisionId(uuid4()), Pagination.WORD_EXPORT, 2, 0, 1)
    assert location.page == 2


def test_word_input_rejects_fields(tmp_path: Path) -> None:
    source = synthetic_docx(tmp_path / "synthetic.docx", "<w:fldSimple/>")
    with pytest.raises(DocumentError, match="champs"):
        validate_word_input(source.read_bytes())
    assert read_docx_preview(source)[0] == source.read_bytes()


@pytest.mark.parametrize("fail", [False, True])
def test_word_com_read_only_and_cleanup(tmp_path, monkeypatch, fail):
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock

    from document_reviewer.review_workspace import adapters

    source = synthetic_docx(tmp_path / "synthetic.docx")
    destination = tmp_path / "output.pdf"
    word = Mock()
    word.AutomationSecurity = 2
    word.Options.UpdateLinksAtOpen = True
    document = word.Documents.Open.return_value

    def export(path, format_id):
        assert word.AutomationSecurity == 3
        assert word.Options.UpdateLinksAtOpen is False
        assert (path, format_id) == (str(destination), 17)
        if fail:
            raise RuntimeError("synthetic Word failure")

    document.ExportAsFixedFormat.side_effect = export
    windows = SimpleNamespace(
        GENERIC_READ=1,
        FILE_SHARE_READ=2,
        OPEN_EXISTING=3,
        FILE_ATTRIBUTE_NORMAL=4,
    )
    com = Mock()
    files = Mock()
    files.GetDriveType.return_value = 3
    monkeypatch.setattr(adapters, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setitem(sys.modules, "pythoncom", com)
    monkeypatch.setitem(sys.modules, "win32file", files)
    monkeypatch.setitem(sys.modules, "win32con", windows)
    monkeypatch.setitem(sys.modules, "win32com.client", SimpleNamespace(DispatchEx=lambda _: word))
    converter = adapters.WordComConverter()
    if fail:
        with pytest.raises(DocumentError, match="Export Word indisponible"):
            converter.convert(source, destination)
    else:
        converter.convert(source, destination)
    word.Documents.Open.assert_called_once_with(str(source), ReadOnly=True, AddToRecentFiles=False)
    assert word.AutomationSecurity == 2
    assert word.Options.UpdateLinksAtOpen is True
    document.Close.assert_called_once_with(SaveChanges=0)
    word.Quit.assert_called_once_with(SaveChanges=0)
    com.CoUninitialize.assert_called_once_with()
    files.CreateFile.return_value.Close.assert_called_once_with()
