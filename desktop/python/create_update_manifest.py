"""Generate a static update manifest from the validated release archive."""

import hashlib
import json
import re
import sys
from pathlib import Path

REPOSITORY = "Sims07/document-reviewer"


def create_manifest(archive: Path, tag: str, notes: str) -> Path:
    if not re.fullmatch(r"desktop-build-[1-9][0-9]{0,9}", tag):
        raise ValueError("Invalid release tag")
    if not re.fullmatch(r"document-reviewer-python-[0-9]+\.[0-9]+\.[0-9]+\.zip", archive.name):
        raise ValueError("Invalid release archive name")
    size = archive.stat().st_size
    if not 0 < size <= 100 * 1024 * 1024:
        raise ValueError("Invalid archive size")
    with archive.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    data = {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "body": notes.strip()[:12000],
        "assets": [
            {
                "name": archive.name,
                "size": size,
                "digest": f"sha256:{digest}",
                "browser_download_url": (
                    f"https://github.com/{REPOSITORY}/releases/download/{tag}/{archive.name}"
                ),
            }
        ],
    }
    output = archive.parent / "update.json"
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return output


if __name__ == "__main__":
    create_manifest(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]).read_text(encoding="utf-8"))
