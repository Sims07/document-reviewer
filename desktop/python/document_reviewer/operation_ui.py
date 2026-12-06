"""Run finite local I/O without holding the Qt event loop or stacking progress screens."""

from collections.abc import Callable
from concurrent.futures import Future
from typing import TypeVar

from PySide6.QtCore import Qt, QThread, Slot

from .design_system import OperationCover
from .diagnostics import record_handled_exception

_Result = TypeVar("_Result")


class _LocalJob(QThread):
    def __init__(
        self, cover: OperationCover, work: Callable[[], None], finished: Callable[[], None]
    ) -> None:
        super().__init__(cover)
        self.work = work
        self.completed = finished
        self.finished.connect(self.deliver, Qt.ConnectionType.QueuedConnection)

    def run(self) -> None:
        self.work()

    @Slot()
    def deliver(self) -> None:
        self.completed()


class OperationRunner:
    """One local operation at a time; workers must not access Qt widgets."""

    def __init__(self, cover: OperationCover) -> None:
        self.cover = cover
        self.job: _LocalJob | None = None

    def run(
        self,
        title: str,
        work: Callable[[], _Result],
        completed: Callable[[_Result], None],
        failed: Callable[[], None],
    ) -> None:
        if self.job is not None or self.cover.isVisible():
            return
        result: Future[_Result] = Future()

        def run_work() -> None:
            try:
                result.set_result(work())
            except Exception as error:
                record_handled_exception(error)
                result.set_exception(error)

        def finish() -> None:
            finished_job, self.job = self.job, None
            self.cover.end()
            if finished_job is not None:
                finished_job.deleteLater()
            if result.exception() is not None:
                failed()
            else:
                completed(result.result())

        job = _LocalJob(self.cover, run_work, finish)
        self.job = job
        self.cover.start(title, "L’opération se déroule sur ce poste.")
        job.start()
