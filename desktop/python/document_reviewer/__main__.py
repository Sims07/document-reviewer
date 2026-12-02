import argparse
import sys

from PySide6 import __version__
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication

from .design_system import install
from .shell import Workspace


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
    profiles = QObject()
    window = Workspace(profiles)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    window.show()
    if options.smoke:
        QTimer.singleShot(0, window.close)
    result = app.exec()
    del window
    del profiles
    return result


if __name__ == "__main__":
    raise SystemExit(main())
