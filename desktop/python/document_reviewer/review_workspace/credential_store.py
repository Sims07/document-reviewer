"""One private Confluence entry, stored only by the Windows credential manager."""

import json
from dataclasses import asdict

from .ports import CredentialStoreError, LoginScope, SourceLogin

_TARGET = "Document Reviewer / Confluence"
_NOT_FOUND = 1168
_MAX_BLOB_SIZE = 2560


class WindowsConfluenceCredentialStore:
    def load(self) -> SourceLogin | None:
        try:
            import pywintypes
            import win32cred
        except ImportError:
            raise CredentialStoreError from None
        try:
            entry = win32cred.CredRead(_TARGET, win32cred.CRED_TYPE_GENERIC)
        except pywintypes.error as error:
            if error.winerror == _NOT_FOUND:
                return None
            raise CredentialStoreError from None
        try:
            blob = entry["CredentialBlob"]
            if not isinstance(blob, bytes) or len(blob) > _MAX_BLOB_SIZE:
                raise ValueError
            value = json.loads(blob.decode("utf-16-le"))
            scope = value["scope"]
            parts = (scope["origin"], scope["path"], value["username"], value["password"])
            if not all(isinstance(part, str) and part for part in parts):
                raise ValueError
            auto_submit = value.get("auto_submit", False)
            if not isinstance(auto_submit, bool):
                raise ValueError
            return SourceLogin(LoginScope(parts[0], parts[1]), parts[2], parts[3], auto_submit)
        except (KeyError, TypeError, ValueError):
            raise CredentialStoreError from None

    def save(self, login: SourceLogin) -> None:
        try:
            import pywintypes
            import win32cred
        except ImportError:
            raise CredentialStoreError from None
        try:
            # pywin32 b311 converts the write argument to WCHAR. CredRead
            # returns those same UTF-16LE bytes, not a Python string.
            blob = json.dumps(asdict(login), ensure_ascii=False)
            if len(blob.encode("utf-16-le")) > _MAX_BLOB_SIZE:
                raise CredentialStoreError
            win32cred.CredWrite(
                {
                    "Type": win32cred.CRED_TYPE_GENERIC,
                    "TargetName": _TARGET,
                    "CredentialBlob": blob,
                    "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                }
            )
        except (pywintypes.error, TypeError, UnicodeError):
            raise CredentialStoreError from None

    def forget(self) -> None:
        try:
            import pywintypes
            import win32cred
        except ImportError:
            raise CredentialStoreError from None
        try:
            win32cred.CredDelete(_TARGET, win32cred.CRED_TYPE_GENERIC)
        except pywintypes.error as error:
            if error.winerror != _NOT_FOUND:
                raise CredentialStoreError from None
