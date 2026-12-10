"""Local diagnostics and stack traces without exception messages or web content."""

from __future__ import annotations

import json
import logging
import re
import sys
import threading
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

LOG = logging.getLogger("document_reviewer.diagnostics")
_EVENT = re.compile(
    r"(?:session_started|session_closed|previous_session_interrupted|python_exception|"
    r"gui_loop_entered|gui_about_to_quit|gui_loop_returned code=-?[0-9]{1,10}|"
    r"word_external_open_requested|"
    r"word_detached_for_minimize|word_minimize_blocked|word_minimize_hook_unavailable|"
    r"word_native_(?:window_lost|container_released|release_notified)|"
    r"window_(?:minimized|restored|close_requested|close_accepted) "
    r"word=(?:attached|opening|inactive|separate_mode)"
    r"(?: source=(?:qt_spontaneous|application))?|"
    r"web_js_warning|web_js_error|preview_js_warning|preview_js_error|"
    r"(?:web|preview)_renderer_exit reason=[0-9]+ code=-?[0-9]+)"
)
_LOG_NAME = "diagnostics.log"
_TRACE_NAME = "python-errors.log"
_TRACE = logging.getLogger("document_reviewer.python_errors")
_TRACE_LIMIT = 256 * 1024
_MAX_FRAMES = 64
_MAX_CHAIN = 6
_SCOPES = frozenset({"startup_or_main", "callback", "thread", "unraisable", "handled"})
_OPERATIONS = frozenset(
    {
        "application",
        "word_open",
        "word_navigate",
        "word_poll",
        "word_close",
        "word_detach",
        "word_worker",
        "update_check",
        "update_stage",
        "update_install",
        "workspace_navigation",
        "shortcut",
        "diagnostics_export",
        "background_worker",
    }
)
_LINKS = frozenset({"raised", "cause", "context"})
_LIBRARIES = sys.stdlib_module_names | {
    "document_reviewer",
    "PySide6",
    "shiboken6",
    "pywintypes",
    "pythoncom",
    "win32com",
    "win32gui",
    "win32api",
    "win32con",
    "openpyxl",
    "defusedxml",
}
_SYMBOL = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2},[0-9]{3}")


def _symbol(value: object) -> bool:
    return type(value) is str and len(value) <= 160 and bool(_SYMBOL.fullmatch(value))


def _safe_module(value: object) -> str:
    if isinstance(value, str) and _symbol(value) and value.partition(".")[0] in _LIBRARIES:
        return value
    return "(module externe)"


def _number(value: object) -> bool:
    return type(value) is int and -(2**31) <= value < 2**32


def _capture_trace(
    scope: str,
    kind: type[BaseException],
    error: BaseException,
    trace: TracebackType | None,
    *,
    operation: str | None = None,
) -> None:
    if issubclass(kind, (SystemExit, KeyboardInterrupt)):
        return
    if LOG.handlers:
        LOG.error("python_exception")
    chain: list[dict[str, object]] = []
    visited: set[int] = set()
    relation = "raised"
    while len(chain) < _MAX_CHAIN and id(error) not in visited:
        visited.add(id(error))
        frames: deque[tuple[str, str, int]] = deque(maxlen=_MAX_FRAMES)
        while trace is not None:
            frame = trace.tb_frame
            module = frame.f_globals.get("__name__")
            if module == "__main__" and frame.f_globals.get("__package__") == "document_reviewer":
                module = "document_reviewer.__main__"
            module = _safe_module(module)
            symbol = frame.f_code.co_name
            frames.append(
                (
                    module,
                    symbol if module != "(module externe)" and _symbol(symbol) else "?",
                    trace.tb_lineno,
                )
            )
            trace = trace.tb_next
        name = kind.__name__
        exception_module = _safe_module(kind.__module__)
        chain.append(
            {
                "relation": relation,
                "type": (
                    name
                    if exception_module != "(module externe)" and _symbol(name)
                    else "Exception"
                ),
                "module": exception_module,
                "codes": {
                    key: value
                    for key in ("errno", "winerror", "hresult")
                    if _number(value := getattr(error, key, None))
                },
                "frames": list(frames),
            }
        )
        if error.__cause__ is not None:
            error, relation = error.__cause__, "cause"
        elif not error.__suppress_context__ and error.__context__ is not None:
            error, relation = error.__context__, "context"
        else:
            break
        kind, trace = type(error), error.__traceback__
    record: dict[str, object] = {"scope": scope, "chain": chain}
    if operation in _OPERATIONS:
        record["operation"] = operation
    payload = json.dumps(record, ensure_ascii=True)
    if _TRACE.handlers:
        _TRACE.error("%s", payload)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]
    lines = _decode_trace(f"{stamp} {payload}")
    if lines:
        try:
            print("Exception Python | " + "\n".join(lines), file=sys.stderr, flush=True)
        except (OSError, ValueError):
            pass  # A closed console must not interfere with application recovery.


def record_handled_exception(error: BaseException, operation: str = "application") -> None:
    """Report a caught exception without printing its potentially sensitive message."""
    _capture_trace("handled", type(error), error, error.__traceback__, operation=operation)


def _valid_module(value: object) -> bool:
    return isinstance(value, str) and (value == "(module externe)" or value == _safe_module(value))


def _decode_trace(line: str) -> list[str]:
    stamp, separator, raw = line.rstrip("\n").partition(" {")
    if not separator or not _DATE.fullmatch(stamp) or len(raw) > _TRACE_LIMIT:
        return []
    try:
        record = json.loads("{" + raw)
    except (ValueError, RecursionError):
        return []
    if not isinstance(record, dict):
        return []
    scope, chain = record.get("scope"), record.get("chain")
    if not isinstance(scope, str) or scope not in _SCOPES:
        return []
    if not isinstance(chain, list) or not 1 <= len(chain) <= _MAX_CHAIN:
        return []
    operation = record.get("operation")
    if operation is not None and (
        scope != "handled" or not isinstance(operation, str) or operation not in _OPERATIONS
    ):
        return []
    label = f"{scope}/{operation}" if operation else scope
    lines = [f"{stamp} | {label}"]
    for entry in chain:
        if not isinstance(entry, dict):
            return []
        name, module, relation = entry.get("type"), entry.get("module"), entry.get("relation")
        if not _symbol(name) or not isinstance(relation, str) or relation not in _LINKS:
            return []
        if not _valid_module(module):
            return []
        codes, frames = entry.get("codes"), entry.get("frames")
        if not isinstance(codes, dict) or not isinstance(frames, list) or len(frames) > _MAX_FRAMES:
            return []
        if any(
            key not in {"errno", "winerror", "hresult"} or not _number(value)
            for key, value in codes.items()
        ):
            return []
        details = "".join(f" {key}={value}" for key, value in codes.items())
        lines.append(f"  {relation}: {module}.{name}{details}")
        for frame in frames:
            if not isinstance(frame, list) or len(frame) != 3:
                return []
            origin, symbol, number = frame
            if not _valid_module(origin):
                return []
            if (symbol != "?" and not _symbol(symbol)) or not _number(number) or number < 1:
                return []
            lines.append(f"    {origin}.{symbol}:{number}")
    return lines


class SafeEvents(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return bool(
            not record.exc_info and not record.stack_info and _EVENT.fullmatch(record.getMessage())
        )


@contextmanager
def _python_exception_hooks() -> Iterator[None]:
    previous_hook = sys.excepthook
    previous_thread_hook = threading.excepthook
    previous_unraisable_hook = sys.unraisablehook

    def report_exception(
        kind: type[BaseException], value: BaseException, traceback: TracebackType | None
    ) -> None:
        _capture_trace("callback", kind, value, traceback)

    def report_thread(args: threading.ExceptHookArgs) -> None:
        if args.exc_value is not None:
            _capture_trace("thread", args.exc_type, args.exc_value, args.exc_traceback)

    def report_unraisable(args: sys.UnraisableHookArgs) -> None:
        if args.exc_type is not None and args.exc_value is not None:
            _capture_trace("unraisable", args.exc_type, args.exc_value, args.exc_traceback)

    try:
        sys.excepthook = report_exception
        threading.excepthook = report_thread
        sys.unraisablehook = report_unraisable
        yield
    except BaseException as error:
        _capture_trace("startup_or_main", type(error), error, error.__traceback__)
        raise
    finally:
        sys.excepthook = previous_hook
        threading.excepthook = previous_thread_hook
        sys.unraisablehook = previous_unraisable_hook


@contextmanager
def local_diagnostics(directory: Path) -> Iterator[bool]:
    handler = None
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            directory / _LOG_NAME, maxBytes=256 * 1024, backupCount=2, encoding="utf-8"
        )
        trace_handler = RotatingFileHandler(
            directory / _TRACE_NAME, maxBytes=_TRACE_LIMIT, backupCount=2, encoding="utf-8"
        )
    except OSError:
        if handler is not None:
            handler.close()
        print("Diagnostics locaux indisponibles.", file=sys.stderr)
        with _python_exception_hooks():
            yield False
        return
    trace_handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    previous_trace_level, previous_trace_propagate = _TRACE.level, _TRACE.propagate
    _TRACE.setLevel(logging.ERROR)
    _TRACE.propagate = False
    _TRACE.addHandler(trace_handler)
    handler.addFilter(SafeEvents())
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    previous_level, previous_propagate = LOG.level, LOG.propagate
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    LOG.addHandler(handler)
    marker = directory / "session-active"
    try:
        try:
            if marker.exists():
                LOG.warning("previous_session_interrupted")
            marker.touch()
        except OSError:
            print("Suivi de session indisponible.", file=sys.stderr)
        LOG.info("session_started")
        with _python_exception_hooks():
            yield True
        LOG.info("session_closed")
        try:
            marker.unlink(missing_ok=True)
        except OSError:
            print("Suivi de session indisponible.", file=sys.stderr)
    finally:
        _TRACE.removeHandler(trace_handler)
        trace_handler.close()
        _TRACE.setLevel(previous_trace_level)
        _TRACE.propagate = previous_trace_propagate
        LOG.removeHandler(handler)
        handler.close()
        LOG.setLevel(previous_level)
        LOG.propagate = previous_propagate


def _check_destination(directory: Path, destination: Path) -> None:
    reserved = [
        directory / (name + suffix)
        for name in (_LOG_NAME, _TRACE_NAME)
        for suffix in ("", ".1", ".2")
    ]
    reserved.append(directory / "session-active")
    if destination.resolve() in {path.resolve() for path in reserved}:
        raise ValueError("Choose a destination outside the active logs.")


def export_diagnostics(directory: Path, destination: Path) -> None:
    paths = [directory / f"{_LOG_NAME}.2", directory / f"{_LOG_NAME}.1", directory / _LOG_NAME]
    _check_destination(directory, destination)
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


def export_python_trace(directory: Path, destination: Path) -> bool:
    paths = [
        directory / f"{_TRACE_NAME}.2",
        directory / f"{_TRACE_NAME}.1",
        directory / _TRACE_NAME,
    ]
    _check_destination(directory, destination)
    reports = []
    for path in paths:
        if path.is_file():
            with path.open(encoding="utf-8", errors="replace") as stream:
                # A normal rotated trace is at most 256 Kio; bound reads of edited logs too.
                for line in stream.read(_TRACE_LIMIT).splitlines():
                    if report := _decode_trace(line):
                        reports.append("\n".join(report))
    if not reports:
        return False
    destination.write_text("\n\n".join(reports) + "\n", encoding="utf-8")
    return True
