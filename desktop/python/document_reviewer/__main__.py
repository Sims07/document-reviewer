import argparse
import os
import sys
from contextlib import ExitStack
from datetime import datetime
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6 import __version__
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QPushButton

from .design_system import install, shortcut_icon_bytes
from .desktop_shortcut import ShortcutError, create_desktop_shortcut
from .diagnostics import export_diagnostics, local_diagnostics
from .review_findings.adapters.sqlite_store import SQLiteFindingStore, default_database_path
from .review_findings.application import ReviewFindings
from .shell import Workspace
from .updates.adapters import check_release, read_build_metadata, stage_release
from .updates.ui import UpdatePanel

APP_USER_MODEL_ID = "DocumentReviewer.Desktop"


def identify_windows_app() -> None:
    if sys.platform != "win32":
        return
    from ctypes import c_wchar_p, windll

    result = windll.shell32.SetCurrentProcessExplicitAppUserModelID(c_wchar_p(APP_USER_MODEL_ID))
    if result != 0:
        print("Identité de la barre des tâches Windows indisponible.", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="Document Reviewer")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--diagnostic", action="store_true")
    modes.add_argument("--smoke", action="store_true")
    options = parser.parse_args()
    if options.diagnostic:
        print(f"Python {sys.version.split()[0]} / PySide6 {__version__} / {sys.platform}")
        return 0
    identify_windows_app()
    app = QApplication(sys.argv[:1])
    app.setOrganizationName("Document Reviewer")
    app.setApplicationName("DocumentReviewer")
    install(app)
    if options.smoke and app.windowIcon().pixmap(32, 32).isNull():
        print("Icône Document Reviewer absente ou illisible.", file=sys.stderr)
        return 1
    with ExitStack() as cleanup:
        profiles = QObject()
        database = (
            Path(cleanup.enter_context(TemporaryDirectory())) / "reviews.sqlite3"
            if options.smoke
            else default_database_path()
        )
        diagnostics_dir = database.parent / "diagnostics"
        diagnostics_available = not options.smoke and cleanup.enter_context(
            local_diagnostics(diagnostics_dir)
        )
        store = SQLiteFindingStore(database)
        findings = ReviewFindings(store, store, lambda: datetime.now().astimezone())
        window = Workspace(profiles, database=database, findings=findings)
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        root = os.environ.get("DR_INSTALL_ROOT")
        if root and not options.smoke:
            build, version = read_build_metadata(Path(__file__).resolve().parents[1])
            panel = UpdatePanel(
                app,
                window,
                build,
                lambda: check_release(build),
                lambda release, cancel: stage_release(Path(root), release, cancel),
                os.environ.get("DR_UPDATE_RESULT", ""),
                version=version,
                restart_blocker=window.word_close_blocker,
            )
            window.statusBar().addPermanentWidget(panel)
        shortcut_root = (
            Path(root) if root and sys.platform == "win32" and not options.smoke else None
        )
        if diagnostics_available or shortcut_root is not None:
            add_desktop_help(
                window, diagnostics_dir if diagnostics_available else None, shortcut_root
            )
        window.show()
        if options.smoke:
            QTimer.singleShot(0, window.close)
        result = app.exec()
        del window
        del profiles
        return result


def add_desktop_help(
    window: Workspace, diagnostics_dir: Path | None, shortcut_root: Path | None = None
) -> None:
    help_button = QPushButton("Aide", window)
    help_button.setToolTip("Aide et actions de Document Reviewer")
    menu = QMenu(help_button)
    if shortcut_root is not None:
        shortcut = menu.addAction("Créer un raccourci sur le Bureau")
        shortcut.triggered.connect(partial(save_desktop_shortcut, window, shortcut_root))
    if diagnostics_dir is not None:
        diagnostics = menu.addAction("Exporter les diagnostics techniques…")
        diagnostics.triggered.connect(partial(save_diagnostics, window, diagnostics_dir))
    help_button.setMenu(menu)
    window.statusBar().addPermanentWidget(help_button)


def save_desktop_shortcut(window: Workspace, install_root: Path) -> None:
    try:
        icon = shortcut_icon_bytes(window.windowIcon())
        path = create_desktop_shortcut(install_root, icon)
    except (ShortcutError, ValueError) as error:
        QMessageBox.warning(window, "Raccourci Bureau", str(error))
        return
    QMessageBox.information(
        window, "Raccourci Bureau", f"« {path.stem} » est disponible sur le Bureau."
    )


def save_diagnostics(window: Workspace, directory: Path) -> None:
    destination, _ = QFileDialog.getSaveFileName(
        window, "Exporter les diagnostics locaux", "diagnostics.txt", "Texte (*.txt)"
    )
    if not destination:
        return
    try:
        export_diagnostics(directory, Path(destination))
    except (OSError, ValueError):
        QMessageBox.warning(
            window, "Diagnostics", "Export impossible. Choisissez un autre fichier."
        )
    else:
        QMessageBox.information(window, "Diagnostics", "Diagnostics exportés localement.")


if __name__ == "__main__":
    raise SystemExit(main())
