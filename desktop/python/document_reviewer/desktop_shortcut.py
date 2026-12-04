"""Create a Windows shortcut to the installation's stable launcher."""

import sys
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

SHORTCUT_NAME = "Document Reviewer"
ICON_FILE = "document-reviewer.ico"


class ShortcutError(Exception):
    """The shortcut could not be created without replacing an unrelated file."""


def shortcut_path(
    desktop: Path, launcher: Path, read_target: Callable[[Path], Path | None]
) -> Path:
    first_free = None
    for number in range(1, 21):
        label = SHORTCUT_NAME if number == 1 else f"{SHORTCUT_NAME} ({number})"
        candidate = desktop / f"{label}.lnk"
        if not candidate.exists() and not candidate.is_symlink():
            if first_free is None:
                first_free = candidate
        elif not candidate.is_symlink() and read_target(candidate) == launcher:
            return candidate
    if first_free is None:
        raise ShortcutError("Aucun nom de raccourci disponible sur le Bureau.")
    return first_free


def create_desktop_shortcut(install_root: Path, icon: bytes) -> Path:
    if sys.platform != "win32":
        raise ShortcutError("Le raccourci Bureau est disponible sur Windows.")
    try:
        import pythoncom
        from win32com.shell import shell, shellcon
    except ImportError as exc:
        raise ShortcutError("Les composants Windows nécessaires sont indisponibles.") from exc

    try:
        pythoncom.CoInitialize()
        try:
            desktop = Path(shell.SHGetSpecialFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, False))
            return write_desktop_shortcut(install_root, desktop, icon)
        finally:
            pythoncom.CoUninitialize()
    except (OSError, pythoncom.com_error) as exc:
        raise ShortcutError("Impossible d’écrire le raccourci sur le Bureau.") from exc


def write_desktop_shortcut(install_root: Path, desktop: Path, icon: bytes) -> Path:
    """Write to the supplied Desktop folder using the Windows Shell Link API."""
    import pythoncom
    from win32com.shell import shell

    root = install_root.resolve()
    launcher = root / "Start.cmd"
    if not launcher.is_file() or not (root / "launcher.py").is_file():
        raise ShortcutError("Relancez Document Reviewer depuis le Start.cmd de l’installation.")
    if not desktop.is_absolute() or not desktop.is_dir():
        raise ShortcutError("Le dossier Bureau de Windows est indisponible.")

    def read_target(path: Path) -> Path | None:
        try:
            link = pythoncom.CoCreateInstance(
                shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
            )
            link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
            target, _ = link.GetPath(0)
            return Path(target) if target and not link.GetArguments() else None
        except (OSError, pythoncom.com_error):
            return None

    destination = shortcut_path(desktop, launcher, read_target)
    icon_path = root / ICON_FILE
    with TemporaryDirectory(dir=root, prefix="dr-icon-") as directory:
        temporary_icon = Path(directory) / ICON_FILE
        temporary_icon.write_bytes(icon)
        temporary_icon.replace(icon_path)

    link = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
    )
    link.SetPath(str(launcher))
    link.SetWorkingDirectory(str(root))
    link.SetDescription("Ouvrir Document Reviewer")
    link.SetIconLocation(str(icon_path), 0)
    with TemporaryDirectory(dir=desktop, prefix="dr-shortcut-") as directory:
        temporary_link = Path(directory) / destination.name
        link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(temporary_link), 0)
        if destination.exists() or destination.is_symlink():
            if destination.is_symlink() or read_target(destination) != launcher:
                raise ShortcutError("Ce raccourci existe déjà. Réessayez sans le remplacer.")
            temporary_link.replace(destination)
        else:
            temporary_link.rename(destination)
    return destination
