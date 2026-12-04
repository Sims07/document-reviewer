"""Standalone Windows probe: host only a newly opened, synthetic Word window."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import uuid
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
            '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>DAL fictif - test Word natif</w:t>'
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


def matching_windows(
    windows: list[tuple[int, str, str]], previous: set[int], token: str
) -> list[int]:
    """Never select an existing window or a different application's document."""
    if not token:
        return []
    return [
        handle
        for handle, class_name, title in windows
        if handle not in previous and class_name == "OpusApp" and token in title
    ]


def has_visible_word_window(
    windows: list[tuple[int, str, str]], visible_handles: set[int]
) -> bool:
    """Hidden Office implementation windows do not prevent a new probe."""
    return any(
        handle in visible_handles and class_name == "OpusApp"
        for handle, class_name, _ in windows
    )


def attachment_confirmed(is_child: bool, word_root: int, probe_root: int) -> bool:
    """Qt may choose a different native parent inside the same top-level window."""
    return is_child or (probe_root != 0 and word_root == probe_root)


def main() -> int:
    if sys.platform != "win32":
        print("Ce test necessite Windows et Word Desktop.")
        return 2

    import pywintypes
    import win32con
    import win32gui
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtGui import QCloseEvent, QWindow
    from PySide6.QtWidgets import (
        QApplication,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QSplitter,
        QVBoxLayout,
        QWidget,
    )

    def windows() -> list[tuple[int, str, str]]:
        result: list[tuple[int, str, str]] = []

        def collect(handle: int, unused: object) -> bool:
            del unused
            try:
                result.append(
                    (handle, win32gui.GetClassName(handle), win32gui.GetWindowText(handle))
                )
            except pywintypes.error:
                # A window can disappear while enumerating.
                return True
            return True

        win32gui.EnumWindows(collect, None)
        return result

    class Probe(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.token = "DR-Word-B-" + uuid.uuid4().hex[:12]
            directory = Path(tempfile.mkdtemp(prefix="dr-word-native-test-"))
            self.sample = directory / (self.token + ".docx")
            create_sample(self.sample)
            self.previous: set[int] = set()
            self.deadline = 0.0
            self.confirm_deadline = 0.0
            self.handle: int | None = None
            self.foreign: QWindow | None = None
            self.container: QWidget | None = None
            self.original_style = 0
            self.original_ex_style = 0
            self.original_placement: tuple[object, ...] = ()
            self.setWindowTitle("Document Reviewer - POC B : fenetre Word native")
            self.resize(1350, 850)
            root = QVBoxLayout(self)
            self.status = QLabel("Fermez les autres documents Word avant de commencer.")
            self.status.setWordWrap(True)
            root.addWidget(self.status)
            bar = QHBoxLayout()
            root.addLayout(bar)
            self.open_button = QPushButton("Ouvrir Word et integrer")
            self.open_button.clicked.connect(self.open_word)
            bar.addWidget(self.open_button)
            self.detach_button = QPushButton("Detacher Word")
            self.detach_button.setEnabled(False)
            self.detach_button.clicked.connect(self.detach)
            bar.addWidget(self.detach_button)
            check = QPushButton("Verifier les commentaires enregistres")
            check.clicked.connect(self.verify)
            bar.addWidget(check)
            self.split = QSplitter(Qt.Orientation.Horizontal)
            self.split.setChildrenCollapsible(False)
            root.addWidget(self.split, 1)
            self.host = QWidget()
            self.host_layout = QVBoxLayout(self.host)
            self.host_layout.setContentsMargins(0, 0, 0, 0)
            self.placeholder = QLabel("Le vrai Word doit apparaitre ici.")
            self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.host_layout.addWidget(self.placeholder)
            self.split.addWidget(self.host)
            other = QWidget()
            other_layout = QVBoxLayout(other)
            other_layout.addWidget(QLabel("Referentiel fictif"))
            other_layout.addWidget(QLabel("Testez le ruban Revision, Ctrl+Alt+M, puis Ctrl+S."))
            focus_button = QPushButton("Tester le retour du focus")
            other_layout.addWidget(focus_button)
            other_layout.addStretch()
            self.split.addWidget(other)
            self.split.setSizes([1000, 350])
            location = QLabel(f"Document fictif local : {self.sample}")
            location.setWordWrap(True)
            location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            root.addWidget(location)
            self.timer = QTimer(self)
            self.timer.setInterval(250)
            self.timer.timeout.connect(self.poll)

        def say(self, message: str, state: str = "") -> None:
            prefixes = {"error": "Erreur : ", "success": "OK : ", "warning": "Attention : "}
            prefix = prefixes.get(state, "")
            self.status.setText(prefix + message)
            self.status.setAccessibleDescription(prefix + message)

        def open_word(self) -> None:
            before = windows()
            visible = {handle for handle, _, _ in before if win32gui.IsWindowVisible(handle)}
            if has_visible_word_window(before, visible):
                self.say("Fermez les fenetres Word visibles, puis reessayez.", "error")
                return
            self.previous = {handle for handle, _, _ in before}
            self.open_button.setEnabled(False)
            self.say("Ouverture de Word : recherche de la fenetre du document fictif...")
            try:
                os.startfile(str(self.sample))
            except OSError:
                self.say("Ouverture refusee. Verifiez Word et l'association DOCX.", "error")
                self.open_button.setEnabled(True)
                return
            self.deadline = time.monotonic() + 60
            self.timer.start()

        def poll(self) -> None:
            if self.handle is not None:
                if not win32gui.IsWindow(self.handle):
                    self.timer.stop()
                    self.say("Word a ete ferme. Fermez le POC puis recommencez.")
                    self.detach_button.setEnabled(False)
                    self.handle = None
                return
            visible = [item for item in windows() if win32gui.IsWindowVisible(item[0])]
            candidates = matching_windows(visible, self.previous, self.token)
            if len(candidates) == 1:
                self.timer.stop()
                self.embed(candidates[0])
            elif len(candidates) > 1 or time.monotonic() >= self.deadline:
                self.timer.stop()
                self.say(
                    "Fenetre Word unique non trouvee. Word est laisse intact ; "
                    "verifiez les dialogues ou l'association DOCX.",
                    "error",
                )
                self.open_button.setEnabled(True)

        def embed(self, handle: int) -> None:
            try:
                # Capture state before Qt reparents the foreign HWND.
                self.original_style = win32gui.GetWindowLong(handle, win32con.GWL_STYLE)
                self.original_ex_style = win32gui.GetWindowLong(handle, win32con.GWL_EXSTYLE)
                self.original_placement = win32gui.GetWindowPlacement(handle)
                foreign = QWindow.fromWinId(handle)
                if foreign is None:
                    self.say("Qt refuse cette fenetre native.", "error")
                    return
                # Force a native parent before embedding, not during verification.
                self.host.winId()
                self.handle = handle
                self.foreign = foreign
                self.container = QWidget.createWindowContainer(foreign, self.host)
                self.container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                self.placeholder.hide()
                self.host_layout.addWidget(self.container)
                self.detach_button.setEnabled(True)
                self.timer.start()
                self.say("Fenetre detectee. Verification de son integration en cours...")
                self.confirm_deadline = time.monotonic() + 5.0
                QTimer.singleShot(250, self.confirm_parent)
            except (pywintypes.error, RuntimeError):
                self.say("Integration refusee. Utilisez Detacher si disponible.", "error")
                if self.handle is not None:
                    self.detach_button.setEnabled(True)

        def confirm_parent(self) -> None:
            if self.handle is None or self.container is None:
                return
            try:
                # Check the native root too: Qt can insert its own intermediate HWNDs.
                probe_root = int(self.winId())
                word_root = win32gui.GetAncestor(self.handle, win32con.GA_ROOT)
                is_child = bool(win32gui.IsChild(int(self.host.winId()), self.handle))
                if attachment_confirmed(is_child, word_root, probe_root):
                    self.say(
                        "Rattachement Word confirme. Testez le ruban et les commentaires.",
                        "success",
                    )
                    return
            except pywintypes.error:
                pass  # The native hierarchy can change while Qt finishes embedding.
            if time.monotonic() < self.confirm_deadline:
                QTimer.singleShot(250, self.confirm_parent)
            else:
                self.say(
                    "Word detecte, rattachement technique non confirme. "
                    "Verifiez visuellement le panneau, le redimensionnement et Detacher.",
                    "warning",
                )

        def detach(self) -> bool:
            self.timer.stop()
            handle, foreign = self.handle, self.foreign
            if handle is not None and win32gui.IsWindow(handle):
                try:
                    if foreign is not None:
                        foreign.setParent(None)
                    win32gui.SetParent(handle, 0)
                    win32gui.SetWindowLong(handle, win32con.GWL_STYLE, self.original_style)
                    win32gui.SetWindowLong(handle, win32con.GWL_EXSTYLE, self.original_ex_style)
                    win32gui.SetWindowPlacement(handle, self.original_placement)
                    win32gui.SetWindowPos(
                        handle,
                        0,
                        0,
                        0,
                        0,
                        0,
                        win32con.SWP_NOMOVE
                        | win32con.SWP_NOSIZE
                        | win32con.SWP_NOZORDER
                        | win32con.SWP_FRAMECHANGED,
                    )
                    win32gui.ShowWindow(handle, win32con.SW_SHOW)
                    if win32gui.GetParent(handle):
                        raise RuntimeError("parent")
                except (pywintypes.error, RuntimeError):
                    self.say(
                        "Detachement non confirme. Ne forcez pas la fermeture de Word.", "error"
                    )
                    return False
            if self.container is not None:
                self.host_layout.removeWidget(self.container)
                self.container.hide()
                self.container.deleteLater()
            self.container = None
            self.foreign = None
            self.handle = None
            self.placeholder.show()
            self.detach_button.setEnabled(False)
            self.say("Word laisse intact. Enregistrez puis fermez le document dans Word.")
            return True

        def verify(self) -> None:
            count = count_comments(self.sample)
            if count is None:
                self.say(
                    "Fichier indisponible : enregistrez et fermez Word puis reessayez.", "error"
                )
            else:
                self.say(
                    f"Commentaires enregistres sur disque : {count}.",
                    "success" if count else "",
                )

        def closeEvent(self, event: QCloseEvent) -> None:
            if self.detach():
                event.accept()
            else:
                event.ignore()

    app = QApplication(sys.argv)
    probe = Probe()
    probe.show()
    smoke = "--smoke" in sys.argv
    if smoke:
        QTimer.singleShot(0, probe.close)
    result = app.exec()
    if smoke:
        probe.sample.unlink()
        probe.sample.parent.rmdir()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
