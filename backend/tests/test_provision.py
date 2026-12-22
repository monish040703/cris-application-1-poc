from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app import provision

URL = "postgresql+psycopg://cris_erp_provisioner@127.0.0.1:5432/cris_erp_production"
APPROVED = {
    "owner": "cris_erp_owner",
    "oid": 33000,
    "marker": "cris-erp-production:" + "1" * 32,
    "target_revision": provision.REQUIRED_REVISION,
    "first_admin_approved": True,
    "provisioner": provision.PRODUCTION_PROVISIONER,
    "first_admin_ticket": "CHG-100",
}


@pytest.mark.parametrize(
    "url",
    [
        URL.replace("5432", "55432"),
        URL.replace("production", "dev"),
        URL.replace("provisioner", "runtime"),
        URL + "?hostaddr=127.0.0.2",
    ],
)
def test_production_bootstrap_rejects_wrong_target_before_approval_lookup(monkeypatch, url):
    lookup = Mock()
    monkeypatch.setattr(provision, "approval", lookup)
    with pytest.raises(ValueError):
        provision.production_bootstrap_config(url)
    lookup.assert_not_called()


def test_production_bootstrap_requires_separate_first_admin_approval(monkeypatch):
    lookup = Mock(return_value={**APPROVED, "first_admin_approved": False})
    monkeypatch.setattr(provision, "approval", lookup)
    with pytest.raises(ValueError, match="first-Admin approval"):
        provision.production_bootstrap_config(URL)
    lookup.return_value = APPROVED
    target, approved = provision.production_bootstrap_config(URL)
    assert target.username == provision.PRODUCTION_PROVISIONER
    assert approved == APPROVED


@pytest.mark.parametrize("failure", [None, "identity", "revision", "privileges"])
def test_live_catalog_provisioning_gate(failure):
    connection = Mock()
    identity = (
        *provision.PRODUCTION_TARGET,
        provision.PRODUCTION_PROVISIONER,
        provision.PRODUCTION_PROVISIONER,
        APPROVED["owner"],
        APPROVED["oid"],
        APPROVED["marker"],
        17,
        False,
    )
    identity_result = Mock()
    identity_result.one.return_value = (
        (*identity[:6], 99, *identity[7:]) if failure == "identity" else identity
    )
    revision_result = Mock()
    revision_result.scalars.return_value.all.return_value = (
        [] if failure == "revision" else [provision.REQUIRED_REVISION]
    )
    privileges = Mock()
    privileges.scalar_one.return_value = failure != "privileges"
    connection.exec_driver_sql.side_effect = [identity_result, revision_result, privileges]
    if failure:
        with pytest.raises(ValueError, match=failure):
            provision.verify_production_bootstrap(connection, APPROVED)
    else:
        provision.verify_production_bootstrap(connection, APPROVED)


def test_bootstrap_creates_one_admin_and_audits_without_secret(monkeypatch):
    db = Mock()
    admin = SimpleNamespace(id=uuid4(), active=True, protected=True)
    db.scalar.side_effect = [admin, None]
    monkeypatch.setattr(provision, "hash_password", lambda _password: "test-encoded-hash")
    provision.bootstrap(db, "first-admin@example.test", "Fictional Admin", "fixture passphrase")
    user, membership, audit = (call.args[0] for call in db.add.call_args_list)
    assert user.must_change_password and membership.user_id == user.id
    assert membership.role_id == admin.id
    assert audit.action == "admin.bootstrapped" and audit.target_id == str(user.id)
    assert audit.details == {"reason": "operator_cli_bootstrap"}
    db.commit.assert_called_once()


def test_bootstrap_fails_when_admin_membership_already_exists():
    db = Mock()
    db.scalar.side_effect = [SimpleNamespace(id=uuid4(), active=True, protected=True), uuid4()]
    with pytest.raises(ValueError, match="already provisioned"):
        provision.bootstrap(db, "another@example.test", "Fictional Admin", "fixture passphrase")
    db.add.assert_not_called()
    db.commit.assert_not_called()
