import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app import production_migration as guard

URL = "postgresql+psycopg://cris_erp_migrator@127.0.0.1:5432/cris_erp_production"


@pytest.mark.parametrize(
    "url",
    [
        URL.replace("cris_erp_production", "cris_erp_dev"),
        URL.replace("cris_erp_production", "cris_application_1"),
        URL.replace("cris_erp_production", "cris_application_1_poc_concurrency"),
        URL.replace("5432", "55432"),
        URL.replace("migrator", "runtime"),
        URL + "?host=elsewhere",
    ],
)
def test_production_guard_rejects_unapproved_urls(url):
    with pytest.raises(ValueError):
        guard.production_url(url)


def test_production_online_preflight_fails_closed(tmp_path, monkeypatch):
    assert guard.production_url(URL).database == guard.PRODUCTION_TARGET[2]
    marker = "cris-erp-production:" + "1" * 32
    path = tmp_path / "approval.json"
    monkeypatch.setenv("CRIS_PRODUCTION_APPROVAL_FILE", str(path))
    data = dict(
        host="127.0.0.1",
        port=5432,
        database="cris_erp_production",
        migrator="cris_erp_migrator",
        owner="cris_erp_owner",
        oid=500,
        marker=marker,
    )
    path.write_text(json.dumps(data))
    assert guard.approval() == data
    connection = Mock()
    identity = (
        *guard.PRODUCTION_TARGET,
        guard.PRODUCTION_MIGRATOR,
        guard.PRODUCTION_MIGRATOR,
        data["owner"],
        500,
        marker,
        17,
        False,
    )
    result = connection.exec_driver_sql.return_value
    result.one.return_value = identity
    result.scalar_one.return_value = True
    guard.verify_target(connection, data)
    result.scalar_one.return_value = False
    with pytest.raises(RuntimeError, match="empty owned schemas"):
        guard.verify_target(connection, data)
    result.one.return_value = (*identity[:6], 501, *identity[7:])
    with pytest.raises(RuntimeError, match="Unexpected production database identity"):
        guard.verify_target(connection, data)


def test_backup_requires_approval_hash_and_decodable_archive(tmp_path, monkeypatch):
    archive = tmp_path / "postgres.dump"
    archive.write_bytes(b"offline fixture")
    data = dict(
        target_revision=guard.REQUIRED_REVISION,
        backup_verified=True,
        provisioning_approved=False,
        change_ticket="CHG-007",
        backup_path=str(archive),
        pg_restore_path=str(tmp_path / "pg_restore"),
        backup_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
    )
    run = Mock(return_value=SimpleNamespace(stdout=";     dbname: cris_erp_production\n"))
    monkeypatch.setattr(guard.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="verified backup"):
        guard.verify_backup(data)
    run.assert_not_called()
    data["provisioning_approved"] = True
    with pytest.raises(RuntimeError, match="verified backup"):
        guard.verify_backup({**data, "target_revision": "0007_drawing_file_decisions"})
    run.assert_not_called()
    guard.verify_backup(data)
    assert run.call_count == 2
    run.return_value.stdout = ";     dbname: cris_erp_dev\n"
    with pytest.raises(RuntimeError, match="verified backup"):
        guard.verify_backup(data)
    archive.write_bytes(b"different")
    with pytest.raises(RuntimeError, match="verified backup"):
        guard.verify_backup(data)
