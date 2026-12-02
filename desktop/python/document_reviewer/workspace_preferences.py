"""Local application preferences, separate from the campaign database."""

from pathlib import Path

from PySide6.QtCore import QSettings


class WorkspacePreferences:
    def __init__(self, path: Path) -> None:
        self.settings = QSettings(str(path), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)

    def text(self, key: str, default: str = "") -> str:
        value = self.settings.value(key, default)
        return value if isinstance(value, str) else default

    def integer(self, key: str, default: int, minimum: int, maximum: int) -> int:
        try:
            value = int(self.text(key))
        except ValueError:
            return default
        return value if minimum <= value <= maximum else default

    def write(self, key: str, value: str, *, immediate: bool = False) -> bool:
        previous = self.settings.value(key) if immediate else None
        self.settings.setValue(key, value)
        if not immediate or self.sync():
            return True
        if previous is None:
            self.settings.remove(key)
        else:
            self.settings.setValue(key, previous)
        return False

    def reset_display(self) -> None:
        self.settings.remove("display")

    def sync(self) -> bool:
        self.settings.sync()
        return self.settings.status() == QSettings.Status.NoError
