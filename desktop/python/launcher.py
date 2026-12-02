"""Stable launcher: activate a staged build only after an isolated smoke test."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TextIO

from document_reviewer.updates.adapters import read_build
from document_reviewer.updates.api import UPDATE_EXIT

ROOT = Path(__file__).resolve().parent


def package_path(root: Path, build: int) -> Path:
    return root / ".versions" / str(build)


def load_active(root: Path) -> tuple[Path, Path]:
    pointer = root / ".active-build"
    if not pointer.exists():
        return root, root / ".venv"
    data = json.loads(pointer.read_text(encoding="ascii"))
    build, environment = data["build"], data["environment"]
    if type(build) is not int or type(environment) is not int or not 0 <= environment <= build:
        raise ValueError("Pointeur de version invalide")
    package = package_path(root, build)
    if read_build(package) != build:
        raise ValueError("Version active invalide")
    return package, (package_path(root, environment) if environment else root) / ".venv"


def python_path(environment: Path) -> Path:
    return environment / "Scripts" / "python.exe"


def activate(root: Path, active: Path, environment: Path, build: int) -> None:
    if build <= read_build(active):
        raise ValueError("Build non supérieur")
    candidate = package_path(root, build)
    if read_build(candidate) != build:
        raise ValueError("Build non conforme")
    if (candidate / "requirements.lock").read_bytes() != (active / "requirements.lock").read_bytes():
        environment = candidate / ".venv"
        subprocess.run(
            [sys.executable, "-m", "venv", str(environment)], check=True, timeout=120
        )
        subprocess.run(
            [
                str(python_path(environment)),
                "-m",
                "pip",
                "install",
                "--only-binary=:all:",
                "--require-hashes",
                "-r",
                "requirements.lock",
            ],
            cwd=candidate,
            check=True,
            timeout=600,
        )
        subprocess.run(
            [str(python_path(environment)), "-m", "pip", "check"], check=True, timeout=60
        )
    subprocess.run(
        [str(python_path(environment)), "-m", "document_reviewer", "--smoke"],
        cwd=candidate,
        check=True,
        timeout=120,
        env={**os.environ, "DR_INSTALL_ROOT": "", "DR_UPDATE_RESULT": ""},
    )
    env_build = 0 if environment == root / ".venv" else int(environment.parent.name)
    temporary = root / ".active-build.tmp"
    temporary.write_text(json.dumps({"build": build, "environment": env_build}), encoding="ascii")
    temporary.replace(root / ".active-build")


def run(root: Path, arguments: list[str]) -> int:
    result = ""
    while True:
        active, environment = load_active(root)
        marker = root / ".pending-update"
        marker.unlink(missing_ok=True)
        process = subprocess.run(
            [str(python_path(environment)), "-m", "document_reviewer", *arguments],
            cwd=active,
            env={**os.environ, "DR_INSTALL_ROOT": str(root), "DR_UPDATE_RESULT": result},
            check=False,
        )
        if process.returncode != UPDATE_EXIT or not marker.is_file() or arguments:
            return process.returncode
        try:
            print("Installation et verification de la mise a jour...", flush=True)
            activate(root, active, environment, int(marker.read_text(encoding="ascii")))
            result = "success"
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            result = "error"
        finally:
            marker.unlink(missing_ok=True)


def lock_installation(handle: TextIO) -> None:
    # The Windows OS releases this lock if the launcher exits unexpectedly.
    import msvcrt

    handle.write("1")
    handle.flush()
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)


def main() -> int:
    try:
        with (ROOT / ".launcher-lock").open("a+", encoding="ascii") as handle:
            lock_installation(handle)
            return run(ROOT, sys.argv[1:])
    except (OSError, ValueError, KeyError):
        print("Impossible de lancer Document Reviewer. Verifiez qu'il est ferme.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
