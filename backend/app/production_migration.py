"""Identity and recovery gates for first provisioning of the dedicated production DB."""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

PRODUCTION_TARGET = ("127.0.0.1", 5432, "cris_erp_production")
REQUIRED_REVISION = "0008_employee_usernames"
PRODUCTION_MIGRATOR = "cris_erp_migrator"

IDENTITY = """
SELECT host(inet_server_addr()), inet_server_port(), current_database(),
       current_user, session_user, pg_get_userbyid(datdba), oid::bigint,
       shobj_description(oid,'pg_database'),
       current_setting('server_version_num')::int / 10000, pg_is_in_recovery()
FROM pg_database WHERE datname=current_database()
"""
EMPTY = """
SELECT (SELECT count(*) FROM pg_namespace
        WHERE nspname IN ('cris_auth','cris_erp') AND pg_get_userbyid(nspowner)=current_user)=2
 AND NOT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                 WHERE n.nspname IN ('cris_auth','cris_erp'))
 AND NOT EXISTS (SELECT FROM pg_stat_activity
                  WHERE datname=current_database() AND pid<>pg_backend_pid())
 AND EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND rolcanlogin
             AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
             AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid))
"""


def production_url(value, *, role=PRODUCTION_MIGRATOR):
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise ValueError("Invalid or unsafe production migration configuration") from None
    if (
        (url.host, url.port, url.database) != PRODUCTION_TARGET
        or url.drivername != "postgresql+psycopg"
        or url.username != role
        or url.query
        or url.password is not None
        or any(os.getenv(key) for key in ("PGSERVICE", "PGSERVICEFILE", "PGOPTIONS", "PGPASSWORD"))
    ):
        raise ValueError("Invalid or unsafe production migration configuration")
    return url


def approval():
    try:
        path = Path(os.environ["CRIS_PRODUCTION_APPROVAL_FILE"])
        if not path.is_absolute() or path.is_symlink() or path.is_junction():
            raise ValueError
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if (
            data["database"] != PRODUCTION_TARGET[2]
            or data["host"] != PRODUCTION_TARGET[0]
            or data["port"] != PRODUCTION_TARGET[1]
            or data["migrator"] != PRODUCTION_MIGRATOR
            or type(data["oid"]) is not int
            or data["oid"] <= 0
            or not re.fullmatch(r"cris-erp-production:[0-9a-f]{32}", data["marker"])
            or data["owner"] in {PRODUCTION_MIGRATOR, "cris_erp_runtime"}
            or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", data["owner"])
        ):
            raise ValueError
        return data
    except (KeyError, TypeError, ValueError, OSError):
        raise RuntimeError("Invalid production migration approval file") from None


def verify_backup(data):
    try:
        archive = Path(data["backup_path"])
        restore = Path(data["pg_restore_path"])
        if (
            data["target_revision"] != REQUIRED_REVISION
            or data["provisioning_approved"] is not True
            or data["backup_verified"] is not True
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,79}", data["change_ticket"])
            or not archive.is_absolute()
            or archive.is_symlink()
            or archive.is_junction()
            or not restore.is_absolute()
            or restore.name.lower() not in {"pg_restore", "pg_restore.exe"}
            or not re.fullmatch(r"[0-9a-f]{64}", data["backup_sha256"])
        ):
            raise ValueError
        with archive.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != data["backup_sha256"]:
                raise ValueError
        result = subprocess.run(
            [str(restore), "--list", str(archive)],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if not re.search(r"^;\s+dbname:\s+cris_erp_production\s*$", result.stdout, re.MULTILINE):
            raise ValueError
        subprocess.run(
            [str(restore), "--file", os.devnull, str(archive)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=120,
        )
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        raise RuntimeError("Production provisioning approval or verified backup required") from None


def verify_target(connection, data):
    host, port, database = PRODUCTION_TARGET
    expected = (
        host,
        port,
        database,
        PRODUCTION_MIGRATOR,
        PRODUCTION_MIGRATOR,
        data["owner"],
        data["oid"],
        data["marker"],
        17,
        False,
    )
    if tuple(connection.exec_driver_sql(IDENTITY).one()) != expected:
        raise RuntimeError("Unexpected production database identity")
    if connection.exec_driver_sql(EMPTY).scalar_one() is not True:
        raise RuntimeError(
            "Production bootstrap requires two empty owned schemas and exclusive access"
        )


def main():
    """Read-only preflight. No Alembic execution or advisory lock."""
    data = approval()
    url = production_url(os.environ.get("MIGRATION_DATABASE_URL", ""))
    engine = create_engine(
        url,
        poolclass=pool.NullPool,
        hide_parameters=True,
        connect_args={"hostaddr": PRODUCTION_TARGET[0]},
    )
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            verify_target(connection, data)
        print("Production preflight passed. No changes applied.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
