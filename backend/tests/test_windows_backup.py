import hashlib
import runpy
from pathlib import Path
from uuid import uuid4

import pytest

BACKUP = Path(__file__).parents[2] / "deploy/windows/backup.py"


def test_backup_archive_must_match_database_manifest(tmp_path):
    helper = runpy.run_path(str(BACKUP))
    path = tmp_path / "cad"
    path.mkdir()
    file_id = str(uuid4())
    body = b"fictional drawing bytes"
    (path / file_id).write_bytes(body)
    tar = tmp_path / "cad.tar.gz"
    helper["archive_files"](path, tar)
    checksum = hashlib.sha256(body).hexdigest()
    manifest = f"{file_id}|{len(body)}|{checksum}\n"
    helper["verify_cad_archive"](manifest, tar)
    with pytest.raises(ValueError, match="missing"):
        helper["verify_cad_archive"](f"{uuid4()}|{len(body)}|{checksum}", tar)
    with pytest.raises(ValueError, match="checksum mismatch"):
        helper["verify_cad_archive"](f"{file_id}|{len(body)}|{'0' * 64}", tar)
    assert helper["REQUIRED_REVISION"] == "0008_employee_usernames"
