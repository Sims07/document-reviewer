import os
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon, QImage

from document_reviewer.design_system import application_icon, shortcut_icon_bytes
from document_reviewer.desktop_shortcut import (
    ICON_FILE,
    ShortcutError,
    shortcut_path,
    write_desktop_shortcut,
)


def test_same_icon_as_the_application(qapp) -> None:
    icon = application_icon()
    data = shortcut_icon_bytes(icon)
    exported = QImage.fromData(data, "ICO")
    assert not exported.isNull()
    assert exported.size() == QSize(256, 256)
    original = icon.pixmap(256, 256).toImage()
    for x, y in ((1, 1), (12, 128), (180, 190)):
        assert exported.pixelColor(x, y) == original.pixelColor(x, y)
    with pytest.raises(ValueError, match="icône"):
        shortcut_icon_bytes(QIcon())


def test_shortcut_reuses_matching_target_without_overwriting_other_links(tmp_path: Path) -> None:
    launcher = tmp_path / "installation" / "Start.cmd"
    occupied = tmp_path / "Document Reviewer.lnk"
    occupied.write_bytes(b"other")
    matching = tmp_path / "Document Reviewer (3).lnk"
    matching.write_bytes(b"same")

    def read_target(path: Path) -> Path | None:
        return launcher if path == matching else None

    assert shortcut_path(tmp_path, launcher, read_target) == matching
    matching.unlink()
    assert shortcut_path(tmp_path, launcher, read_target).name == "Document Reviewer (2).lnk"
    assert occupied.read_bytes() == b"other"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Shell Link API")
def test_windows_link_uses_original_launcher_and_the_blue_icon(qapp, qtbot, tmp_path: Path) -> None:
    import pythoncom
    from win32com.shell import shell

    root = tmp_path / "Installation de test"
    desktop = tmp_path / "Bureau redirigé de test"
    root.mkdir()
    desktop.mkdir()
    target = root / "Start.cmd"
    target.write_bytes(b'@echo off\r\necho launched>"%~dp0opened.txt"\r\n')
    (root / "launcher.py").touch()
    other = desktop / "Document Reviewer.lnk"
    other.write_bytes(b"un autre raccourci ne doit pas etre remplace")
    icon = shortcut_icon_bytes(application_icon())

    pythoncom.CoInitialize()
    try:
        path = write_desktop_shortcut(root, desktop, icon)
        assert path == desktop / "Document Reviewer (2).lnk"
        assert path.stat().st_size > 0
        assert other.read_bytes().startswith(b"un autre raccourci")
        link = pythoncom.CoCreateInstance(
            shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
        )
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
        assert Path(link.GetPath(0)[0]) == target
        assert Path(link.GetWorkingDirectory()) == root
        icon_path, index = link.GetIconLocation()
        assert (Path(icon_path), index) == (root / ICON_FILE, 0)
        assert (root / ICON_FILE).read_bytes() == icon
        assert write_desktop_shortcut(root, desktop, icon) == path
        assert len(list(desktop.glob("*.lnk"))) == 2

        os.startfile(str(path))
        opened = root / "opened.txt"
        qtbot.waitUntil(lambda: opened.is_file() and opened.stat().st_size > 0, timeout=10000)
        assert opened.read_text(encoding="ascii").strip() == "launched"

        target.unlink()
        with pytest.raises(ShortcutError, match="Start.cmd"):
            write_desktop_shortcut(root, desktop, icon)
    finally:
        pythoncom.CoUninitialize()
