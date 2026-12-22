"""Identity guard for the dedicated Mac development cluster."""

import os
import re

from app.concurrency_target import IDENTITY_SQL

TARGET = ("127.0.0.1", 55433, "cris_erp_local")
MIGRATOR = "cris_local_migrator"
RUNTIME = "cris_local_runtime"
OWNER = "cris_local_operator"
REVISION = "0008_employee_usernames"


def verify_target(connection, role=MIGRATOR):
    marker = os.environ.get("CRIS_LOCAL_MARKER", "")
    oid = os.environ.get("CRIS_LOCAL_OID", "")
    if not re.fullmatch(r"cris-local:[a-f0-9]{32}", marker) or not re.fullmatch(
        r"[1-9][0-9]+", oid
    ):
        raise RuntimeError("Missing local database identity")
    row = connection.exec_driver_sql(IDENTITY_SQL).one()
    version = int(row[5])
    expected = (*TARGET, role, role, str(version), False, OWNER, marker)
    if version // 10000 != 17 or tuple(row) != expected:
        raise RuntimeError("Unexpected local database identity")
    actual_oid = connection.exec_driver_sql(
        "SELECT oid::bigint FROM pg_database WHERE datname=current_database()"
    ).scalar_one()
    if actual_oid != int(oid):
        raise RuntimeError("Unexpected local database OID")
