import hashlib
import json

import pytest

from create_update_manifest import create_manifest
from document_reviewer.updates.adapters import parse_release


def test_generated_manifest_matches_client(tmp_path):
    archive = tmp_path / "document-reviewer-python-1.2.3.zip"
    payload = b"synthetic archive"
    archive.write_bytes(payload)
    manifest = create_manifest(archive, "desktop-build-8", "Nouveautés")
    release = parse_release(json.loads(manifest.read_text(encoding="utf-8")), 7)
    assert release is not None
    assert release.build == 8
    assert release.version == "1.2.3"
    assert release.size == len(payload)
    assert release.digest == hashlib.sha256(payload).hexdigest()
    assert release.notes == "Nouveautés"


@pytest.mark.parametrize("tag", ["invalid", "desktop-build-0", "../escape"])
def test_manifest_rejects_invalid_tag(tmp_path, tag):
    archive = tmp_path / "document-reviewer-python-1.2.3.zip"
    archive.write_bytes(b"synthetic")
    with pytest.raises(ValueError):
        create_manifest(archive, tag, "")
    assert not (tmp_path / "update.json").exists()
