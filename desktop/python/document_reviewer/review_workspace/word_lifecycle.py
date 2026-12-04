"""Save and close only the DAL identified by our captured native Word window."""

import ctypes
import os
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast
from uuid import UUID

from ..diagnostics import record_handled_exception


@dataclass(frozen=True)
class WordSaveCloseResult:
    closed: bool
    message: str = ""


class _Document(Protocol):
    @property
    def FullName(self) -> str: ...
    @property
    def ReadOnly(self) -> bool: ...
    @property
    def ProtectionType(self) -> int: ...
    @property
    def Saved(self) -> bool: ...
    @property
    def Application(self) -> "_Word": ...
    def Save(self) -> None: ...
    def Close(self, *, SaveChanges: int) -> None: ...


class _Documents(Protocol):
    @property
    def Count(self) -> int: ...
    def Item(self, index: int) -> _Document: ...


class _Word(Protocol):
    @property
    def BackgroundSavingStatus(self) -> int: ...
    @property
    def Documents(self) -> _Documents: ...


class _Target(Protocol):
    def is_current(self) -> bool: ...
    def document(self) -> _Document: ...


_TARGET_ERROR = "Le DAL ouvert n’a pas pu être identifié avec certitude. Aucune fermeture forcée."
_PROTECTED_ERROR = "Le DAL est en lecture seule ou protégé dans Word. Il n’a pas été fermé."
_SAVE_ERROR = "Word n’a pas confirmé l’enregistrement du DAL. Le document n’a pas été fermé."
_CLOSE_ERROR = "Word n’a pas confirmé la fermeture du DAL. Vérifiez le document dans Word."


def _path_key(value: Path) -> str:
    if not value.is_absolute():
        return ""
    return os.path.normcase(str(value.resolve(strict=True)))


def _same_document(document: _Document, expected: str) -> bool:
    try:
        return bool(expected) and _path_key(Path(document.FullName)) == expected
    except (OSError, ValueError):
        return False


def _wait_for_save(application: _Word, timeout: float = 12.0) -> bool:
    # Word.Save may queue a background save; do not read/close the DAL until it drains.
    deadline = time.monotonic() + timeout
    while application.BackgroundSavingStatus != 0:
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)
    return True


def _save_and_close(target: _Target, path: Path) -> WordSaveCloseResult:
    try:
        expected = _path_key(path)
        if not expected or not target.is_current():
            return WordSaveCloseResult(False, _TARGET_ERROR)
        document = target.document()
        if not _same_document(document, expected):
            return WordSaveCloseResult(False, _TARGET_ERROR)
        if document.ReadOnly or document.ProtectionType != -1:  # wdNoProtection
            return WordSaveCloseResult(False, _PROTECTED_ERROR)
        application = document.Application
        if not target.is_current() or not _same_document(document, expected):
            return WordSaveCloseResult(False, _TARGET_ERROR)
    except Exception as error:
        record_handled_exception(error, "word_close")
        return WordSaveCloseResult(False, _TARGET_ERROR)

    try:
        document.Save()
        if not _wait_for_save(application) or not document.Saved:
            return WordSaveCloseResult(False, _SAVE_ERROR)
    except Exception as error:
        record_handled_exception(error, "word_close")
        return WordSaveCloseResult(False, _SAVE_ERROR)

    try:
        if not target.is_current() or not _same_document(document, expected):
            return WordSaveCloseResult(False, _TARGET_ERROR)
        if document.ReadOnly or document.ProtectionType != -1:
            return WordSaveCloseResult(False, _PROTECTED_ERROR)
        # If Word acquires new changes between Save and Close, prompt rather than discard them.
        document.Close(SaveChanges=-2)  # wdPromptToSaveChanges
        if not _wait_for_save(application):
            return WordSaveCloseResult(
                False, "Word termine encore l’enregistrement. Réessayez après sa confirmation."
            )
        documents = application.Documents
        if any(
            _same_document(documents.Item(index), expected)
            for index in range(1, documents.Count + 1)
        ):
            return WordSaveCloseResult(False, _CLOSE_ERROR)
    except Exception as error:
        record_handled_exception(error, "word_close")
        return WordSaveCloseResult(False, _CLOSE_ERROR)
    return WordSaveCloseResult(True)


def _native_window_dispatch(handle: int) -> object:
    if sys.platform != "win32":
        raise OSError("Word Native Object Model unavailable")
    import pythoncom

    guid_type = ctypes.c_byte * 16
    iid = guid_type.from_buffer_copy(UUID("00020400-0000-0000-C000-000000000046").bytes_le)
    pointer = ctypes.c_void_p()
    accessible = ctypes.WinDLL("oleacc").AccessibleObjectFromWindow
    accessible.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.POINTER(guid_type),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    accessible.restype = ctypes.c_long
    status = accessible(handle, 0xFFFFFFF0, ctypes.byref(iid), ctypes.byref(pointer))
    if status < 0 or pointer.value is None:
        raise OSError("Word Native Object Model unavailable")
    try:
        return pythoncom.ObjectFromAddress(pointer.value, pythoncom.IID_IDispatch)
    finally:
        # ObjectFromAddress QueryInterfaces the pointer and owns that new reference.
        # Release the original reference returned by AccessibleObjectFromWindow.
        table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(pointer)


@dataclass(frozen=True)
class _NativeWordTarget:
    handle: int
    owner: tuple[int, int]

    def is_current(self) -> bool:
        import win32gui
        import win32process

        return bool(
            self.handle
            and win32gui.IsWindow(self.handle)
            and win32gui.GetClassName(self.handle) == "OpusApp"
            and win32process.GetWindowThreadProcessId(self.handle) == self.owner
        )

    def document(self) -> _Document:
        import win32gui
        import win32process
        from win32com.client import Dispatch

        candidates: list[int] = []

        def collect(child: int, _parameter: object) -> bool:
            if (
                win32gui.GetClassName(child) == "_WwG"
                and win32process.GetWindowThreadProcessId(child)[1] == self.owner[1]
            ):
                candidates.append(child)
            return True

        win32gui.EnumChildWindows(self.handle, collect, None)
        if not candidates or not self.is_current():
            raise OSError("Word document window unavailable")
        # A window can have split panes. The selected pane’s document must still
        # pass independent exact-path validation before we are allowed to use it.
        child = candidates[0]
        if (
            not win32gui.IsChild(self.handle, child)
            or win32gui.GetClassName(child) != "_WwG"
            or win32process.GetWindowThreadProcessId(child)[1] != self.owner[1]
        ):
            raise OSError("Word document window changed")
        return cast(_Document, Dispatch(_native_window_dispatch(child)).Document)


def save_and_close_word(path: Path, handle: int, owner: tuple[int, int]) -> WordSaveCloseResult:
    """Call on a worker; no COM object is retained across the apartment boundary."""
    if sys.platform != "win32":
        return WordSaveCloseResult(False, _TARGET_ERROR)
    try:
        import pythoncom

        pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
    except Exception as error:
        record_handled_exception(error, "word_close")
        return WordSaveCloseResult(False, _TARGET_ERROR)
    try:
        return _save_and_close(_NativeWordTarget(handle, owner), path)
    finally:
        pythoncom.CoUninitialize()
