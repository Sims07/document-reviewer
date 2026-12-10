"""Visibility and splitter state for the existing review widgets."""

from enum import StrEnum

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from .design_system import splitter
from .workspace_preferences import WorkspacePreferences


class ReviewArrangement(StrEnum):
    TRIPTYCH = "triptych"
    DOCUMENT = "document"
    MEGAOPEX = "megaopex"
    CONFLUENCE = "confluence"
    REFERENCES = "references"
    CONFLUENCE_ONLY = "confluence-only"


_EMBEDDED = {
    ReviewArrangement.TRIPTYCH: "Triptyque",
    ReviewArrangement.DOCUMENT: "Lecture du DAL",
    ReviewArrangement.MEGAOPEX: "Comparer DAL et MegaOPEX",
    ReviewArrangement.CONFLUENCE: "Comparer DAL et Confluence",
}
_SEPARATE = {
    ReviewArrangement.REFERENCES: "MegaOPEX et Confluence",
    ReviewArrangement.CONFLUENCE_ONLY: "Confluence seul",
}
_VISIBLE = {
    ReviewArrangement.TRIPTYCH: ("document", "megaopex", "confluence"),
    ReviewArrangement.DOCUMENT: ("document", "megaopex", "confluence"),
    ReviewArrangement.MEGAOPEX: ("document", "megaopex"),
    ReviewArrangement.CONFLUENCE: ("document", "confluence"),
    ReviewArrangement.REFERENCES: ("megaopex", "confluence"),
    ReviewArrangement.CONFLUENCE_ONLY: ("confluence",),
}


class ReviewLayout(QWidget):
    changed = Signal()

    def __init__(
        self,
        document: QWidget,
        megaopex: QWidget,
        confluence: QWidget,
        preferences: WorkspacePreferences,
    ) -> None:
        super().__init__()
        self.panels = {"document": document, "megaopex": megaopex, "confluence": confluence}
        self.preferences = preferences
        self.word_separate = False
        self.arrangement = self._saved_arrangement()
        self.maximized: str | None = None
        self.horizontal = splitter(Qt.Orientation.Horizontal, review=True)
        self.vertical = splitter(Qt.Orientation.Vertical, review=True)
        self.horizontal.addWidget(document)
        self.horizontal.addWidget(self.vertical)
        self.vertical.addWidget(megaopex)
        self.vertical.addWidget(confluence)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.horizontal)
        self.horizontal.splitterMoved.connect(
            lambda: self._remember_ratio(
                self.horizontal,
                "document-horizontal"
                if self.arrangement == ReviewArrangement.DOCUMENT
                else "horizontal",
            )
        )
        self.vertical.splitterMoved.connect(lambda: self._remember_ratio(self.vertical, "vertical"))
        self._apply()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._apply_sizes()

    @staticmethod
    def all_choices() -> dict[ReviewArrangement, str]:
        return _EMBEDDED | _SEPARATE

    def choices(self) -> dict[ReviewArrangement, str]:
        return _SEPARATE if self.word_separate else _EMBEDDED

    def _preference_key(self) -> str:
        return "display/separate-arrangement" if self.word_separate else "display/arrangement"

    def _saved_arrangement(self) -> ReviewArrangement:
        saved = self.preferences.text(self._preference_key())
        choices = self.choices()
        return next((mode for mode in choices if mode.value == saved), next(iter(choices)))

    def set_word_separate(self, separate: bool) -> None:
        if self.word_separate != separate:
            self.word_separate = separate
            self.arrangement = self._saved_arrangement()
            self.maximized = None
            self._apply()

    def select(self, arrangement: ReviewArrangement) -> None:
        if arrangement not in self.choices():
            return
        self.arrangement = arrangement
        self.maximized = None
        self.preferences.write(self._preference_key(), arrangement.value)
        self._apply()

    def toggle_maximize(self, panel: str) -> None:
        target = self.panels[panel]
        if target.isHidden():
            return
        self.maximized = None if panel == self.maximized else panel
        self._apply()

    def restore(self) -> None:
        if self.maximized is not None:
            self.maximized = None
            self._apply()

    def reset(self) -> None:
        self.arrangement = next(iter(self.choices()))
        self.maximized = None
        self._apply()

    def _apply(self) -> None:
        visible = (self.maximized,) if self.maximized else _VISIBLE[self.arrangement]
        for key, panel in self.panels.items():
            panel.setVisible(key in visible)
        self.vertical.setVisible("megaopex" in visible or "confluence" in visible)
        self._apply_sizes()
        self.changed.emit()

    def _apply_sizes(self) -> None:
        if self.maximized is not None:
            return
        if self.arrangement == ReviewArrangement.DOCUMENT:
            self._set_ratio(self.horizontal, "document-horizontal", 680)
        else:
            self._set_ratio(self.horizontal, "horizontal", 450)
        panels = _VISIBLE[self.arrangement]
        if "megaopex" in panels and "confluence" in panels:
            self._set_ratio(self.vertical, "vertical", 500)

    def _set_ratio(self, splitter_widget: QSplitter, key: str, default: int) -> None:
        ratio = self.preferences.integer(f"display/{key}", default, 1, 999)
        splitter_widget.setSizes([ratio, 1000 - ratio])

    def _remember_ratio(self, splitter_widget: QSplitter, key: str) -> None:
        first, second = splitter_widget.sizes()
        if first and second:
            ratio = min(999, max(1, round(1000 * first / (first + second))))
            self.preferences.write(f"display/{key}", str(ratio))
