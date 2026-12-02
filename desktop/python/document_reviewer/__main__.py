import argparse
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6 import __version__
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication

from .design_system import install
from .shell import Workspace
from .updates.adapters import check_release, read_build, stage_release
from .updates.ui import UpdatePanel


def main() -> int:
    parser = argparse.ArgumentParser(description="Document Reviewer")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--diagnostic", action="store_true")
    modes.add_argument("--smoke", action="store_true")
    options = parser.parse_args()
    if options.diagnostic:
        print(f"Python {sys.version.split()[0]} / PySide6 {__version__} / {sys.platform}")
        return 0
    app = QApplication(sys.argv[:1])
    app.setOrganizationName("Document Reviewer")
    app.setApplicationName("DocumentReviewer")
    install(app)
    with ExitStack() as cleanup:
        profiles = QObject()
        database = (
            Path(cleanup.enter_context(TemporaryDirectory())) / "reviews.sqlite3"
            if options.smoke
            else None
        )
        window = Workspace(profiles, database=database)
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        root = os.environ.get("DR_INSTALL_ROOT")
        if root and not options.smoke:
            build = read_build(Path(__file__).resolve().parents[1])
            panel = UpdatePanel(
                app,
                window,
                build,
                lambda: check_release(build),
                lambda release, cancel: stage_release(Path(root), release, cancel),
                os.environ.get("DR_UPDATE_RESULT", ""),
            )
            window.statusBar().addPermanentWidget(panel)
        window.show()
        if options.smoke:
            QTimer.singleShot(0, window.close)
        result = app.exec()
        del window
        del profiles
        return result


if __name__ == "__main__":
    raise SystemExit(main())
