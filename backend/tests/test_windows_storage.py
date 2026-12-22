import hashlib
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.workflow import storage, windows_storage
from app.workflow.procurement import storage_verified

ROOT = r"\\SERVER\SHARE\CRIS-ERP"


@pytest.mark.parametrize(
    "path",
    [
        r"C:\CAD",
        r"\\SERVER\SHARE",
        ROOT + r"\..\outside",
        ROOT + r"\file:stream",
        ROOT + r"\NUL.txt",
        ROOT + "\\trailing.",
    ],
)
def test_unsafe_unc_paths_rejected(path):
    with pytest.raises(ValueError):
        windows_storage.unc_root(path)


def test_smb_is_exclusive_and_verifies_integrity(tmp_path, monkeypatch):
    settings = SimpleNamespace(
        private_cad_enabled=True,
        cad_storage_backend="windows-smb",
        windows_smb_root=ROOT,
        drawing_max_bytes=100,
    )
    file = SimpleNamespace(id=uuid4(), size=3, sha256=hashlib.sha256(b"cad").digest())
    pins = []

    def handle(path, *, directory=False, write=False):
        if directory:
            pins.append(path)
            return pins.pop
        assert pins[-1] == windows_storage.unc_root(ROOT)
        return (tmp_path / path.name).open("xb" if write else "rb")

    monkeypatch.setattr(windows_storage, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(windows_storage, "windows_handle", handle)
    stream, local_path = storage.open_upload(settings, file.id)
    assert local_path is None
    with stream:
        stream.write(b"cad")
    with pytest.raises(FileExistsError):
        storage.open_upload(settings, file.id)
    with storage.open_verified(settings, file) as verified:
        assert verified.read() == b"cad"
    assert not pins
    (tmp_path / str(file.id)).write_bytes(b"bad")
    with pytest.raises(HTTPException, match="integrity") as exc:
        storage.open_verified(settings, file)
    assert exc.value.status_code == 409


def test_disconnected_smb_fails_download_and_progression(monkeypatch):
    def disconnected(*args, **kwargs):
        raise OSError("Disconnected")

    monkeypatch.setattr(windows_storage, "open_smb", disconnected)
    settings = SimpleNamespace(private_cad_enabled=True, cad_storage_backend="windows-smb")
    db = SimpleNamespace(info={"cad_settings": settings})
    with pytest.raises(HTTPException, match="unavailable") as exc:
        storage_verified(SimpleNamespace(id=uuid4()), db)
    assert exc.value.status_code == 503
