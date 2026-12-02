import sys

from document_reviewer.__main__ import main


def test_diagnostic_entrypoint_does_not_open_the_workspace(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["document-reviewer", "--diagnostic"])

    assert main() == 0
    assert "Python 3.11" in capsys.readouterr().out
