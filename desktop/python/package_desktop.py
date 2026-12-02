"""Build the portable source ZIP from an explicit runtime manifest."""

import argparse
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent


def build(output: Path) -> Path:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    name = f"document-reviewer-python-{version}"
    files = [
        ROOT / file for file in ("Install.cmd", "Start.cmd", "requirements.lock", "WINDOWS.md")
    ]
    files.extend((ROOT / "document_reviewer").rglob("*.py"))
    files.append(ROOT / "document_reviewer" / "preview_assets" / "preview.js")
    output.mkdir(parents=True, exist_ok=True)
    artifact = output / f"{name}.zip"
    with ZipFile(artifact, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(files):
            info = ZipInfo(f"{name}/{path.relative_to(ROOT).as_posix()}")
            content = path.read_text(encoding="utf-8")
            if path.suffix == ".cmd":
                content = content.replace("\n", "\r\n")
            archive.writestr(info, content.encode("utf-8"), compress_type=ZIP_DEFLATED)
    return artifact


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    print(build(parser.parse_args().output))
