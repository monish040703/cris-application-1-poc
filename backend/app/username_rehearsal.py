"""Exact identity checks for the disposable username rehearsal."""

import os
import re

from app.concurrency_target import IDENTITY_SQL, MIGRATOR, OWNER

TARGET = ("127.0.0.1", 55432, "cris_application_1_poc_username_rehearsal")
REVISION = "0008_employee_usernames"


def verify_target(connection, role=MIGRATOR):
    nonce = os.environ.get("CRIS_USERNAME_REHEARSAL_NONCE", "")
    oid = os.environ.get("CRIS_USERNAME_REHEARSAL_OID", "")
    if not re.fullmatch(r"[a-f0-9]{32}", nonce) or not re.fullmatch(r"[1-9][0-9]+", oid):
        raise RuntimeError("Missing private username rehearsal identity")
    expected = (*TARGET, role, role, "170011", False, OWNER, "cris-username-rehearsal:" + nonce)
    if tuple(connection.exec_driver_sql(IDENTITY_SQL).one()) != expected:
        raise RuntimeError("Unexpected username rehearsal database identity")
    if connection.exec_driver_sql(
        "SELECT oid::bigint FROM pg_database WHERE datname=current_database()"
    ).scalar_one() != int(oid):
        raise RuntimeError("Unexpected username rehearsal OID")
