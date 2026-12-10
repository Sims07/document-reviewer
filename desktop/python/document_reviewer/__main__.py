from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from .desktop_shortcut import ShortcutError, create_desktop_shortcut
from .diagnostics import (
    LOG,
    export_diagnostics,
    export_python_trace,
    local_diagnostics,
    record_handled_exception,
)
from .review_findings.adapters.sqlite_store import default_database_path

if TYPE_CHECKING:
    from .shell import Workspace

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
    try:
        if options.diagnostic:
            from PySide6 import __version__

            print(f"Python {sys.version.split()[0]} / PySide6 {__version__} / {sys.platform}")
            return 0
        if options.smoke:
            with TemporaryDirectory() as directory:
                return run_gui(Path(directory) / "reviews.sqlite3", diagnostics=False, smoke=True)
        database = default_database_path()
    except Exception as error:
        record_handled_exception(error, "application")
        raise
    with local_diagnostics(database.parent / "diagnostics") as diagnostics:
        return run_gui(database, diagnostics=diagnostics, smoke=False)


def run_gui(database: Path, *, diagnostics: bool, smoke: bool) -> int:
    from PySide6.QtCore import QObject, Qt, QTimer
    from PySide6.QtWidgets import QApplication

    from .design_system import install
    from .review_findings.adapters.sqlite_store import SQLiteFindingStore
    from .review_findings.application import ReviewFindings
    from .shell import Workspace
    from .updates.adapters import check_release, read_build_metadata, stage_release
    from .updates.ui import UpdatePanel

    identify_windows_app()
    app = QApplication(sys.argv[:1])
    app.setOrganizationName("Document Reviewer")
    app.setApplicationName("DocumentReviewer")
    install(app)
    if smoke and app.windowIcon().pixmap(32, 32).isNull():
        print("Icône Document Reviewer absente ou illisible.", file=sys.stderr)
        return 1
    profiles = QObject()
    store = SQLiteFindingStore(database)
    findings = ReviewFindings(store, store, lambda: datetime.now().astimezone())
    window = Workspace(profiles, database=database, findings=findings)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    root = os.environ.get("DR_INSTALL_ROOT")
    if root and not smoke:
        build, version = read_build_metadata(Path(__file__).resolve().parents[1])
        panel = UpdatePanel(
            app,
            window,
            build,
            lambda: check_release(build),
            lambda release, cancel: stage_release(Path(root), release, cancel),
            os.environ.get("DR_UPDATE_RESULT", ""),
            version=version,
            prepare_restart=window.save_word_before,
        )
        window.statusBar().addPermanentWidget(panel)
    shortcut_root = Path(root) if root and sys.platform == "win32" and not smoke else None
    if diagnostics or shortcut_root is not None:
        add_desktop_help(
            window, database.parent / "diagnostics" if diagnostics else None, shortcut_root
        )
    if diagnostics:
        app.aboutToQuit.connect(lambda: LOG.info("gui_about_to_quit"))
    window.show()
    if smoke:
        QTimer.singleShot(0, window.close)
    if diagnostics:
        LOG.info("gui_loop_entered")
    result = app.exec()
    if diagnostics:
        LOG.info("gui_loop_returned code=%d", result)
    del window
    del profiles
    return result


def add_desktop_help(
    window: Workspace, diagnostics_dir: Path | None, shortcut_root: Path | None = None
) -> None:
    from PySide6.QtWidgets import QMenu, QPushButton

    help_button = QPushButton("Aide", window)
    help_button.setToolTip("Aide et actions de Document Reviewer")
    menu = QMenu(help_button)
    if shortcut_root is not None:
        shortcut = menu.addAction("Créer un raccourci sur le Bureau")
        shortcut.triggered.connect(partial(save_desktop_shortcut, window, shortcut_root))
    if diagnostics_dir is not None:
        diagnostics = menu.addAction("Exporter les diagnostics techniques…")
        diagnostics.triggered.connect(partial(save_diagnostics, window, diagnostics_dir))
        python_trace = menu.addAction("Exporter le journal des exceptions Python…")
        python_trace.triggered.connect(partial(save_python_trace, window, diagnostics_dir))
    help_button.setMenu(menu)
    window.statusBar().addPermanentWidget(help_button)


def save_desktop_shortcut(window: Workspace, install_root: Path) -> None:
    from PySide6.QtWidgets import QMessageBox

    from .design_system import shortcut_icon_bytes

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
    from PySide6.QtWidgets import QFileDialog, QMessageBox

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


def save_python_trace(window: Workspace, directory: Path) -> None:
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    title = "Journal des exceptions Python"
    destination, _ = QFileDialog.getSaveFileName(
        window, title, "exceptions-python.txt", "Texte (*.txt)"
    )
    if not destination:
        return
    try:
        exported = export_python_trace(directory, Path(destination))
    except (OSError, ValueError):
        QMessageBox.warning(window, title, "Export impossible. Choisissez un autre fichier.")
    else:
        QMessageBox.information(
            window,
            title,
            "Journal Python exporté localement."
            if exported
            else "Aucune exception Python enregistrée. Un arrêt natif peut ne pas en produire.",
        )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        # The startup journal / stderr already has the sanitised traceback.
        raise SystemExit(1) from None
