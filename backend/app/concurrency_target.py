"""Exact, disposable PostgreSQL target used by the committed intake rehearsal."""

import re

TARGET = ("127.0.0.1", 55432, "cris_application_1_poc_concurrency")
MIGRATOR = "cris_poc_concurrency_migrator"
RUNTIME = "cris_poc_concurrency_runtime"
OWNER = "cris_poc_admin"
OID = 16788
RUN_ID = "18bd529e7d91a141866f116f4a4a65f3"
START_REVISION = "0003_revised_intake"
REVISION = "0004_production_procurement"
FITTER_REVISION = "0005_fitter_tracking"
CLOSURE_REVISION = "0006_qc_closure"
DRAWING_FILES_REVISION = "0007_drawing_file_decisions"
IDENTITY_SQL = """
SELECT host(inet_server_addr()), inet_server_port(), current_database(), current_user,
       session_user, current_setting('server_version_num'), pg_is_in_recovery(),
       pg_get_userbyid(datdba), shobj_description(oid, 'pg_database')
FROM pg_database WHERE datname = current_database()
"""


def marker(run_id):
    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError(
            "CRIS_CONCURRENCY_RUN_ID must be a private-run identifier of 32 hex digits"
        )
    return "cris-intake-concurrency:" + run_id


def verify_identity(row, role, run_marker):
    if tuple(row) != (*TARGET, role, role, "170011", False, OWNER, run_marker):
        raise RuntimeError("Connected database failed disposable target identity verification")


def verify_rehearsal(connection, role):
    """Verify the named rehearsal database on the actual SQLAlchemy connection."""
    verify_identity(connection.exec_driver_sql(IDENTITY_SQL).one(), role, marker(RUN_ID))
    oid = connection.exec_driver_sql(
        "SELECT oid FROM pg_database WHERE datname = current_database()"
    ).scalar_one()
    if oid != OID:
        raise RuntimeError("Unexpected disposable database OID")
