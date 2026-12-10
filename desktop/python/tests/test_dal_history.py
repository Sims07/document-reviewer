from pathlib import Path
from threading import Event
from xml.sax.saxutils import escape
from zipfile import ZipFile

import pytest
from PySide6.QtWidgets import QPlainTextEdit

from document_reviewer.review_workspace import docx_history, history_ui
from document_reviewer.review_workspace.docx_history import HistoryEntry, read_latest_history
from document_reviewer.review_workspace.word_native_ui import NativeWordPane
from tests.fixtures import synthetic_docx
from tests.test_desktop import open_workspace


def _paragraph(value: str) -> str:
    return f'<w:p><w:r><w:t xml:space="preserve">{escape(value)}</w:t></w:r></w:p>'


def _row(version: str, date_text: str, object_xml: str) -> str:
    fields = (_paragraph(version), _paragraph(date_text), object_xml)
    return "<w:tr>" + "".join(f"<w:tc>{paragraph}</w:tc>" for paragraph in fields) + "</w:tr>"


def _history(*rows: str) -> str:
    return (
        _paragraph("Historique")
        + "<w:tbl>"
        + _row(" Version ", "Date", _paragraph("OBJET"))
        + "".join(rows)
        + "</w:tbl>"
    )


def test_latest_docx_preserves_visible_text_and_paragraphs(tmp_path: Path) -> None:
    object_xml = (
        _paragraph("Conserver  les espaces <validés> & les accents.")
        + "<w:p><w:pPr><w:numPr/></w:pPr><w:r><w:t>Préciser le service.</w:t>"
        "<w:br/><w:t>Ligne suivante</w:t><w:tab/><w:t>Suite.</w:t></w:r>"
        "<w:del><w:r><w:delText>Ancien texte.</w:delText></w:r></w:del></w:p>"
    )
    old = _row("v1.2", "29 novembre 2025", _paragraph("Objet précédent"))
    recent = _row("v1.10", "1er décembre 2025", object_xml)
    blank = _row("", "", _paragraph(""))
    for order in [(old, recent, blank), (recent, old)]:
        path = synthetic_docx(tmp_path / "synthetic.docx", _history(*order))
        assert read_latest_history(path) == HistoryEntry(
            "v1.10",
            "1er décembre 2025",
            "Conserver  les espaces <validés> & les accents.\nPréciser le service.\n"
            "Ligne suivante\tSuite.",
        )


def test_date_tie_uses_numeric_version_not_alphabetical_or_table_order(tmp_path: Path) -> None:
    latest = _row("V1.10", "2026-03-19", _paragraph("Dernière"))
    earlier = _row("V1.9", "19/03/2026", _paragraph("Autre"))
    path = synthetic_docx(tmp_path / "synthetic.docx", _history(latest, earlier))
    assert read_latest_history(path) == HistoryEntry("V1.10", "2026-03-19", "Dernière")


@pytest.mark.parametrize(
    "extra",
    [
        _history(_row("V2", "", _paragraph("Sans date"))),
        _history(_row("V2", "30/02/2025", _paragraph("Date invalide"))),
        _history(_row("V2", "01/12/2025", _paragraph(""))),
        _history(
            _row("V2", "01/12/2025", _paragraph("A")),
            _row("V2.0", "01/12/2025", _paragraph("B")),
        ),
        _history(
            _row("V2", "01/12/2025", _paragraph("A")),
            _row("Révision B", "01/12/2025", _paragraph("B")),
        ),
        _history(
            _row("V3", "30/11/2025", _paragraph("A")),
            _row("V2", "01/12/2025", _paragraph("B")),
        ),
        _history(_row("V2", "01/12/2025", _paragraph("A"))) * 2,
        _history(_row("V2", "01/12/2025", _paragraph("A"))).replace("Historique", "Autre tableau"),
        _history(_row("V2", "01/12/2025", _paragraph("A"))).replace("OBJET", "Description"),
    ],
)
def test_unsupported_ambiguous_documents_are_not_guessed(tmp_path: Path, extra: str) -> None:
    assert read_latest_history(synthetic_docx(tmp_path / "synthetic.docx", extra)) is None


def test_hidden_or_oversized_object_is_not_silently_discarded(tmp_path: Path, monkeypatch) -> None:
    older = _row("V1", "30/11/2025", _paragraph("Objet précédent"))
    recent = _row("V2", "01/12/2025", _paragraph("Objet récent, en entier."))
    in_content_control = f"<w:sdt><w:sdtContent>{recent}</w:sdtContent></w:sdt>"
    path = tmp_path / "synthetic.docx"
    assert read_latest_history(synthetic_docx(path, _history(older, in_content_control))) is None
    ordinary = synthetic_docx(path, _history(older, recent))
    assert read_latest_history(ordinary) is not None
    monkeypatch.setattr(docx_history, "_MAX_OBJECT", 20)
    assert read_latest_history(ordinary) is None


def test_rejects_bad_packages_dtd_and_oversized_xml(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "synthetic.docx"
    path.write_bytes(b"not an archive")
    assert read_latest_history(path) is None
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<!DOCTYPE document [<!ENTITY z "content">]><document>&z;</document>',
        )
    assert read_latest_history(path) is None
    path = synthetic_docx(path, _history(_row("V2", "01/12/2025", _paragraph("Objet"))))
    assert read_latest_history(path) is not None
    monkeypatch.setattr(docx_history, "_MAX_DOCUMENT", 100)
    assert read_latest_history(path) is None


def test_pending_read_is_replaced_without_showing_an_obsolete_result(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    entered_first = Event()
    entered_last = Event()
    finish_first = Event()
    finish_last = Event()
    first, discarded, last = (tmp_path / f"{name}.docx" for name in ("a", "b", "c"))
    paths = []

    def delayed_read(path):
        paths.append(path)
        if path == first:
            entered_first.set()
            finish_first.wait(5)
        elif path == last:
            entered_last.set()
            finish_last.wait(5)
        return HistoryEntry("V1", "01/12/2025", path.name)

    monkeypatch.setattr(history_ui, "read_latest_history", delayed_read)
    preview = history_ui.HistoryPreview()
    qtbot.addWidget(preview)
    preview.load(first)
    try:
        qtbot.waitUntil(entered_first.is_set)
        preview.load(discarded)
        preview.load(last)
        finish_first.set()
        qtbot.waitUntil(entered_last.is_set)
        assert preview.isHidden() and preview.entry is None
        finish_last.set()
        qtbot.waitUntil(preview.isVisible)
        assert preview.entry is not None and preview.entry.object_text == last.name
        assert paths == [first, last]
    finally:
        finish_first.set()
        finish_last.set()


def test_workspace_opens_exact_history_and_clears_on_next_dal(
    qapp, qtbot, tmp_path: Path, monkeypatch
) -> None:
    opened = []
    monkeypatch.setattr(NativeWordPane, "start", lambda _pane, path: opened.append(path))
    with open_workspace(tmp_path / "reviews.sqlite3") as workspace:
        workspace.show()
        service = workspace.campaigns
        product = service.create_product("Produit synthétique")
        version = service.create_version(product.product_id, "v1")
        campaign = service.create_campaign(version.version_id, "Campagne synthétique")
        source = synthetic_docx(
            tmp_path / "DAL-A.docx",
            _history(
                _row("V2", "01/12/2025", _paragraph("Première ligne") + _paragraph("Seconde ligne"))
            ),
        )
        following = synthetic_docx(tmp_path / "DAL-B.docx")
        first, second = service.import_documents(campaign.campaign_id, [source, following])
        workspace.open_item(first.item_id)
        preview = workspace.document.history
        assert opened == [source]
        qtbot.waitUntil(preview.isVisible)
        assert preview.metadata.text() == "V2 · 01/12/2025"
        assert preview.excerpt.accessibleName() == "Première ligne"
        assert preview.open_button.accessibleName() == "Voir la dernière révision enregistrée"
        preview.open_button.click()
        assert preview.dialog is not None
        text = preview.dialog.findChild(QPlainTextEdit)
        assert text is not None and text.isReadOnly()
        assert text.toPlainText() == "Première ligne\nSeconde ligne"
        preview.dialog.reject()
        workspace.open_item(second.item_id)
        assert opened == [source, following]
        assert preview.entry is None and preview.isHidden()
        workspace.show_home()
        assert preview.entry is None and preview.isHidden()


def test_inline_excerpt_elides_before_version_date_and_action(qtbot) -> None:
    preview = history_ui.HistoryPreview()
    qtbot.addWidget(preview)
    text = "La phrase de contrôle est volontairement longue et reste entière dans son dialogue."
    preview.metadata.setText("V2 · 01/12/2025")
    preview.excerpt.set_excerpt(text)
    preview.resize(245, 40)
    preview.show()
    qtbot.waitUntil(lambda: preview.excerpt.text().endswith("…"))
    assert preview.metadata.text() == "V2 · 01/12/2025"
    assert preview.open_button.isVisible() and preview.open_button.isEnabled()
    assert preview.excerpt.accessibleName() == text
    preview.resize(850, 40)
    qtbot.waitUntil(lambda: preview.excerpt.text() == text)


def test_word_separate_history_is_complete_and_scrollable_without_a_dialog(
    qtbot, tmp_path, monkeypatch
) -> None:
    text = "\n".join(f"Section {index} : ADR fictif" for index in range(1, 13))
    monkeypatch.setattr(
        history_ui, "read_latest_history", lambda _path: HistoryEntry("V2", "01/12/2025", text)
    )
    preview = history_ui.HistoryPreview()
    qtbot.addWidget(preview)
    preview.set_inline(True)
    preview.load(tmp_path / "fictif.docx")
    qtbot.waitUntil(preview.inline_body.isVisible)
    assert preview.inline_body.isReadOnly()
    assert preview.inline_body.toPlainText() == text
    assert preview.metadata.text().startswith("Objet · V2")
    height = preview.inline_body.height()
    preview.open_button.click()
    assert preview.inline_body.height() > height
    assert preview.dialog is None
    preview.load(None)
    assert preview.inline_body.isHidden()
