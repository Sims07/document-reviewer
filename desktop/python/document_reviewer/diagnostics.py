"""Local diagnostics: fixed event categories only, no raw exception or web content."""

import logging
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

LOG = logging.getLogger("document_reviewer.diagnostics")
_EVENT = re.compile(
    r"(?:session_started|session_closed|previous_session_interrupted|python_exception|"
    r"word_detached_for_minimize|word_minimize_blocked|word_minimize_hook_unavailable|"
    r"window_(?:minimized|restored|close_accepted) word=(?:attached|opening|inactive)|"
    r"web_js_warning|web_js_error|preview_js_warning|preview_js_error|"
    r"(?:web|preview)_renderer_exit reason=[0-9]+ code=-?[0-9]+)"
)
_LOG_NAME = "diagnostics.log"


class SafeEvents(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return bool(
            not record.exc_info and not record.stack_info and _EVENT.fullmatch(record.getMessage())
        )


@contextmanager
def local_diagnostics(directory: Path) -> Iterator[bool]:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            directory / _LOG_NAME, maxBytes=256 * 1024, backupCount=2, encoding="utf-8"
        )
    except OSError:
        print("Diagnostics locaux indisponibles.", file=sys.stderr)
        yield False
        return
    handler.addFilter(SafeEvents())
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    previous_level, previous_propagate = LOG.level, LOG.propagate
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    LOG.addHandler(handler)
    previous_hook = sys.excepthook
    marker = directory / "session-active"

    def report_exception(
        kind: type[BaseException], value: BaseException, traceback: TracebackType | None
    ) -> None:
        LOG.error("python_exception")
        print("Exception Python non interceptée.", file=sys.stderr)

    try:
        try:
            if marker.exists():
                LOG.warning("previous_session_interrupted")
            marker.touch()
        except OSError:
            print("Suivi de session indisponible.", file=sys.stderr)
        LOG.info("session_started")
        sys.excepthook = report_exception
        yield True
    except BaseException:
        LOG.error("python_exception")
        raise
    else:
        LOG.info("session_closed")
        try:
            marker.unlink(missing_ok=True)
        except OSError:
            print("Suivi de session indisponible.", file=sys.stderr)
    finally:
        sys.excepthook = previous_hook
        LOG.removeHandler(handler)
        handler.close()
        LOG.setLevel(previous_level)
        LOG.propagate = previous_propagate


def export_diagnostics(directory: Path, destination: Path) -> None:
    paths = [directory / f"{_LOG_NAME}.2", directory / f"{_LOG_NAME}.1", directory / _LOG_NAME]
    if destination.resolve() in {path.resolve() for path in paths}:
        raise ValueError("Choose a destination outside the active logs.")
    # Revalidate the allowlist even if a local log has been edited.
    lines = []
    for path in paths:
        if path.is_file():
            with path.open(encoding="utf-8", errors="replace") as stream:
                for line in stream:
                    date, _, rest = line.rstrip("\n").partition(" ")
                    time, _, event = rest.partition(" ")
                    if (
                        re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date)
                        and re.fullmatch(r"[0-9]{2}:[0-9]{2}:[0-9]{2},[0-9]{3}", time)
                        and _EVENT.fullmatch(event)
                    ):
                        lines.append(f"{date} {time} {event}\n")
    destination.write_text("".join(lines), encoding="utf-8")
