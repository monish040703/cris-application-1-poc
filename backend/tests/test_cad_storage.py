"""Exercise the actual private filesystem adapter without a database."""

from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.workflow.procurement import storage_verified
from app.workflow.storage import open_verified, private_directory


def test_cad_integrity_survives_new_adapter_instance(tmp_path):
    settings = SimpleNamespace(
        private_cad_enabled=True, private_storage_dir=tmp_path / "cad", drawing_max_bytes=1024
    )
    data = b"%PDF-1.7\nfictional drawing"
    file = SimpleNamespace(id=uuid4(), size=len(data), sha256=sha256(data).digest())
    path = private_directory(settings, file.id, create=True)
    path.touch(mode=0o600)
    path.write_bytes(data)
    fresh_settings = SimpleNamespace(**vars(settings))
    with open_verified(fresh_settings, file) as stream:
        assert stream.read() == data
    session = SimpleNamespace(info={"cad_settings": fresh_settings})
    assert storage_verified(file, session)
    path.write_bytes(data.replace(b"fictional", b"different"))
    assert not storage_verified(file, session)
    with pytest.raises(HTTPException, match="integrity"):
        open_verified(fresh_settings, file)


def test_cad_verifier_refuses_disabled_and_symlink_storage(tmp_path):
    file = SimpleNamespace(id=uuid4(), size=4, sha256=sha256(b"test").digest())
    settings = SimpleNamespace(
        private_cad_enabled=False, private_storage_dir=tmp_path / "cad", drawing_max_bytes=1024
    )
    with pytest.raises(HTTPException, match="not enabled"):
        private_directory(settings, file.id, create=True)
    assert not settings.private_storage_dir.exists()
    settings.private_cad_enabled = True
    path = private_directory(settings, file.id, create=True)
    target = tmp_path / "unrelated"
    target.write_bytes(b"test")
    path.symlink_to(target)
    with pytest.raises(HTTPException, match="unavailable"):
        open_verified(settings, file)


@pytest.mark.parametrize("smb", [False, True])
def test_upload_and_download_handlers_use_verified_bytes(client, tmp_path, monkeypatch, smb):
    from unittest.mock import MagicMock

    from app.workflow import routes
    from app.workflow.models import DrawingFile

    settings = client.app.state.settings
    monkeypatch.setattr(settings, "private_cad_enabled", True)
    monkeypatch.setattr(settings, "private_storage_dir", tmp_path / "private")
    if smb:
        from app.workflow import windows_storage

        (tmp_path / "private").mkdir()
        monkeypatch.setattr(settings, "cad_storage_backend", "windows-smb")
        monkeypatch.setattr(
            windows_storage,
            "open_smb",
            lambda _, file_id, *, write=False: (tmp_path / "private" / str(file_id)).open(
                "xb" if write else "rb"
            ),
        )
    actor, order_id = uuid4(), uuid4()
    db = MagicMock()
    identity = SimpleNamespace(db=db, user=SimpleNamespace(id=actor))
    order = SimpleNamespace(
        id=order_id,
        owner_id=actor,
        stage="Designer",
        workflow_version=2,
        billing_ready=False,
        production_owner_id=None,
    )
    monkeypatch.setattr(routes.service, "get_order", MagicMock(return_value=order))
    monkeypatch.setattr(
        routes.service, "actor_assignment", lambda *_: SimpleNamespace(stage="Designer")
    )
    monkeypatch.setattr(routes.actions, "approved", lambda *_: False)
    monkeypatch.setattr("app.workflow.routes.role_keys", lambda *_: {"designer"})
    client.app.dependency_overrides[routes.require_drawing_upload] = lambda: identity
    client.app.dependency_overrides[routes.require_drawing_download] = lambda: identity

    data = b"%PDF-1.7\nfictional HTTP upload"
    url = f"/api/v1/work-orders/{order_id}/files"
    uploaded = client.post(url, params={"filename": "drawing.pdf"}, content=data)
    assert uploaded.status_code == 201
    metadata = next(
        call.args[0] for call in db.add.call_args_list if isinstance(call.args[0], DrawingFile)
    )
    assert metadata.order_id == order_id and metadata.sha256 == sha256(data).digest()
    db.scalar.return_value = metadata
    received = client.get(uploaded.json()["url"])
    assert received.status_code == 200 and received.content == data
    assert received.headers["content-disposition"].startswith("attachment")
    (settings.private_storage_dir / str(metadata.id)).write_bytes(b"x" * len(data))
    assert client.get(uploaded.json()["url"]).status_code == 409
    if smb:

        def disconnected(*args, **kwargs):
            raise OSError("SMB disconnected")

        db.reset_mock()
        monkeypatch.setattr(windows_storage, "open_smb", disconnected)
        assert client.get(uploaded.json()["url"]).status_code == 503
        assert client.post(url, params={"filename": "drawing.pdf"}, content=data).status_code == 503
        db.add.assert_not_called()
        db.commit.assert_not_called()
    db.scalar.return_value = None
    assert client.get(uploaded.json()["url"]).status_code == 404


def test_downstream_download_ignores_rejected_held_and_pending_files(client, tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    from app.workflow import procurement, routes

    settings = client.app.state.settings
    monkeypatch.setattr(settings, "private_cad_enabled", True)
    monkeypatch.setattr(settings, "private_storage_dir", tmp_path / "released")
    order_id, actor = uuid4(), uuid4()
    revision = SimpleNamespace(id=uuid4(), submitted_at=True, decision="Approved")
    order = SimpleNamespace(id=order_id, production_owner_id=actor)
    db = MagicMock()
    identity = SimpleNamespace(db=db, user=SimpleNamespace(id=actor))
    client.app.dependency_overrides[routes.require_drawing_download] = lambda: identity
    monkeypatch.setattr(routes.service, "get_order", lambda *_: order)
    monkeypatch.setattr(routes.actions, "latest_revision", lambda *_: revision)
    monkeypatch.setattr(routes, "role_keys", lambda *_: {"production"})
    files = []
    data = b"%PDF-1.7\nfictional approval"
    for _ in range(80):
        file = SimpleNamespace(
            id=uuid4(),
            order_id=order_id,
            uploaded_by=uuid4(),
            size=len(data),
            sha256=sha256(data).digest(),
            name="drawing.pdf",
            content_type="application/pdf",
        )
        path = private_directory(settings, file.id, create=True)
        path.touch(mode=0o600)
        path.write_bytes(data)
        files.append(file)
    monkeypatch.setattr(procurement, "revision_files", lambda *_: files)
    entries = {
        files[index].id: [SimpleNamespace(decision=decision)]
        for index, decision in enumerate(("Approved", "Approved", "Rejected", "On Hold"))
    }
    monkeypatch.setattr(
        "app.workflow.drawing_decisions.decision_history", lambda *_: {revision.id: entries}
    )
    for index, file in enumerate(files):
        db.scalar.return_value = file
        response = client.get(f"/api/v1/work-orders/{order_id}/files/{file.id}")
        assert response.status_code == (200 if index < 2 else 404)
        if index < 2:
            assert response.content == data
    assert len(list(settings.private_storage_dir.iterdir())) == 80
