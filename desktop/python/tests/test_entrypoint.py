import os
import subprocess
import sys

import pytest

from document_reviewer.__main__ import APP_USER_MODEL_ID, main


def test_diagnostic_entrypoint_does_not_open_the_workspace(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["document-reviewer", "--diagnostic"])

    assert main() == 0
    assert "Python 3.11" in capsys.readouterr().out


def test_smoke_closes_its_temporary_database_without_touching_the_profile(tmp_path) -> None:
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    profile = tmp_path / "profile"
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import gc; gc.disable(); from document_reviewer.__main__ import main; "
            "raise SystemExit(main())",
            "--smoke",
        ],
        env={
            **os.environ,
            "TEMP": str(temporary),
            "TMP": str(temporary),
            "TMPDIR": str(temporary),
            "LOCALAPPDATA": str(profile),
            "DR_INSTALL_ROOT": "",
        },
        check=True,
        timeout=30,
    )
    assert not list(temporary.rglob("reviews.sqlite3*"))
    assert not profile.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows taskbar identity")
def test_windows_shell_reports_document_reviewer_as_a_distinct_app() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from ctypes import byref, c_wchar_p, windll; "
            "from document_reviewer.__main__ import identify_windows_app; "
            "identify_windows_app(); ident = c_wchar_p(); "
            "assert windll.shell32.GetCurrentProcessExplicitAppUserModelID(byref(ident)) == 0; "
            f"assert ident.value == {APP_USER_MODEL_ID!r}; "
            "windll.ole32.CoTaskMemFree(ident)",
        ],
        check=True,
        timeout=30,
    )
