"""Standalone Windows OLE probe. Only opens its own synthetic DOCX."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def create_sample(path: Path) -> None:
    parts = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-'
            'package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.'
            'openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '</Types>'
        ),
        "_rels/.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
            'officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>'
        ),
        "word/document.xml": (
            f'<w:document xmlns:w="{WORD_NS}"><w:body>'
            '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>DAL fictif - test Word OLE</w:t>'
            '</w:r></w:p><w:p><w:r><w:t>Selectionnez cette phrase pour ajouter '
            'un commentaire de test.</w:t></w:r></w:p>'
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
            '</w:body></w:document>'
        ),
    }
    with ZipFile(path, "x", ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)


def count_comments(path: Path) -> int | None:
    """Return None if the expected saved DOCX cannot be read."""
    try:
        with ZipFile(path) as archive:
            if "word/document.xml" not in archive.namelist():
                return None
            if "word/comments.xml" not in archive.namelist():
                return 0
            root = fromstring(archive.read("word/comments.xml"))
            return len(root.findall(f"{{{WORD_NS}}}comment"))
    except (OSError, BadZipFile, ValueError, ParseError, DefusedXmlException):
        return None


def main() -> int:
    if sys.platform != "win32":
        print("Ce test necessite Windows et Word Desktop.")
        return 2

    from PySide6.QtWidgets import (
        QApplication,
        QLabel,
        QPushButton,
        QSplitter,
        QVBoxLayout,
        QWidget,
    )

    app = QApplication(sys.argv)
    try:
        from PySide6.QtAxContainer import QAxWidget
    except ImportError:
        print("QtAxContainer indisponible dans cet environnement Python.")
        return 2

    directory = Path(tempfile.mkdtemp(prefix="dr-word-ole-test-"))
    sample = directory / "DAL-fictif.docx"
    output = directory / "DAL-commente.docx"
    create_sample(sample)

    window = QWidget()
    window.setWindowTitle("Document Reviewer - POC Word OLE (document fictif)")
    window.resize(1150, 750)
    layout = QVBoxLayout(window)
    status = QLabel("Pret. Ouvrir Word integre pour commencer.")
    status.setWordWrap(True)
    layout.addWidget(status)
    open_button = QPushButton("Ouvrir Word integre")
    layout.addWidget(open_button)
    save_button = QPushButton("Enregistrer une copie et verifier les commentaires")
    save_button.setEnabled(False)
    layout.addWidget(save_button)
    check_button = QPushButton("Verifier les fichiers enregistres")
    layout.addWidget(check_button)
    splitter = QSplitter()
    layout.addWidget(splitter, 1)
    word = QAxWidget()
    splitter.addWidget(word)
    other = QLabel(
        "Panneau referentiel fictif\n\n"
        "Cliquez ici puis revenez dans Word.\n"
        "Deplacez le separateur.\n"
        "Dans Word : selectionnez une phrase, Ctrl+Alt+M,\n"
        "saisissez et publiez un commentaire fictif."
    )
    other.setWordWrap(True)
    splitter.addWidget(other)
    splitter.setSizes([850, 300])
    location = QLabel(f"Fichiers de test : {directory}")
    location.setWordWrap(True)
    layout.addWidget(location)

    def verify() -> None:
        original_count = count_comments(sample)
        output_count = count_comments(output)
        status.setText(
            f"Commentaires sur disque : document initial = {original_count}, "
            f"copie = {output_count}. None = fichier absent ou illisible. "
            "Un commentaire visible dans Word ne suffit pas a prouver son enregistrement."
        )

    def open_word() -> None:
        open_button.setEnabled(False)
        status.setText("Activation OLE en cours...")
        status.repaint()
        if not word.setControl(str(sample)) or word.isNull():
            status.setText("Activation OLE refusee ou indisponible. Ne changez pas les politiques.")
            return
        status.setText(
            "Objet OLE initialise. Verifiez visuellement que Word est dans le panneau, "
            "pas dans une fenetre separee."
        )
        save_button.setEnabled(True)

    ole_error: int | None = None

    def save_copy() -> None:
        nonlocal ole_error
        ole_error = None
        if output.exists():
            status.setText("Copie deja presente. Relancez le POC pour un nouveau test.")
            return
        status.setText("Tentative SaveAs2 via OLE...")
        status.repaint()
        word.dynamicCall("SaveAs2(const QVariant&, const QVariant&)", [str(output), 16])
        if ole_error is None:
            verify()
        else:
            status.setText(f"SaveAs2 refuse ou indisponible : {ole_error}.")

    def ole_exception(code: int, source: str, desc: str, help_text: str) -> None:
        nonlocal ole_error
        ole_error = code
        del source, desc, help_text
        status.setText(f"Erreur OLE : {code}. Aucun changement de securite a effectuer.")

    word.exception.connect(ole_exception)
    open_button.clicked.connect(open_word)
    save_button.clicked.connect(save_copy)
    check_button.clicked.connect(verify)
    window.show()
    result = app.exec()
    # Do not call Word.Application.Quit: it may own unrelated documents.
    word.clear()
    print("Test termine. Les fichiers fictifs restent dans le dossier temporaire indique.")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
