"""Prepare or serve a dedicated Mac development database. Never target other clusters."""

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.local_target import MIGRATOR, OWNER, REVISION, RUNTIME, TARGET, verify_target
from app.provision import bootstrap

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent / ".local" / "mac-dev"
DATA = ROOT / "postgres"
BIN = Path(os.environ.get("CRIS_PG_BIN", "/opt/homebrew/opt/postgresql@17/bin"))
ORIGIN = "https://127.0.0.1:5443"
HOST, PORT, DB = TARGET


def url(role):
    return f"postgresql+psycopg://{role}@{HOST}:{PORT}/{DB}"


def pg(tool, *args):
    subprocess.run([str(BIN / tool), *args], check=True)


def start_database():
    if (
        subprocess.run(
            [str(BIN / "pg_ctl"), "-D", str(DATA), "status"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        != 0
    ):
        pg("pg_ctl", "-D", str(DATA), "-l", str(ROOT / "postgres.log"), "-w", "start")


def configure(role):
    os.environ.update(
        PGPASSFILE=str(ROOT / f"{role}.pgpass"),
        PGHOSTADDR=HOST,
        CRIS_LOCAL_MARKER=(ROOT / "marker").read_text(),
        CRIS_LOCAL_OID=(ROOT / "oid").read_text(),
    )


def initialize():
    ROOT.mkdir(parents=True, mode=0o700)
    marker = "cris-local:" + secrets.token_hex(16)
    (ROOT / "marker").write_text(marker)
    passwords = {role: secrets.token_urlsafe(32) for role in (OWNER, MIGRATOR, RUNTIME)}
    pwfile = ROOT / "operator.initial"
    pwfile.write_text(passwords[OWNER] + "\n")
    pg(
        "initdb",
        "-D",
        str(DATA),
        "--username",
        OWNER,
        "--pwfile",
        str(pwfile),
        "--auth=scram-sha-256",
        "--encoding=UTF8",
        "--no-locale",
    )
    pwfile.unlink()
    with (DATA / "postgresql.conf").open("a") as config:
        config.write(f"\nlisten_addresses = '127.0.0.1'\nport = {PORT}\n")
        config.write("unix_socket_directories = ''\npassword_encryption = 'scram-sha-256'\n")
    for role, password in passwords.items():
        database = "*" if role == OWNER else DB
        (ROOT / f"{role}.pgpass").write_text(f"{HOST}:{PORT}:{database}:{role}:{password}\n")
    (DATA / "pg_hba.conf").write_text(
        f"host postgres,{DB} {OWNER} 127.0.0.1/32 scram-sha-256\n"
        f"host {DB} {MIGRATOR},{RUNTIME} 127.0.0.1/32 scram-sha-256\n"
        "host all all 0.0.0.0/0 reject\n"
    )
    start_database()
    os.environ["PGPASSFILE"] = str(ROOT / f"{OWNER}.pgpass")
    with psycopg.connect(
        host=HOST, port=PORT, dbname="postgres", user=OWNER, autocommit=True
    ) as db:
        with db.cursor() as cur:
            for role in (MIGRATOR, RUNTIME):
                cur.execute(
                    sql.SQL("CREATE ROLE {} LOGIN NOINHERIT PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(passwords[role])
                    )
                )
            cur.execute("CREATE DATABASE cris_erp_local TEMPLATE template0")
            cur.execute("REVOKE ALL ON DATABASE cris_erp_local FROM PUBLIC")
            cur.execute(
                "GRANT CONNECT ON DATABASE cris_erp_local TO "
                "cris_local_migrator, cris_local_runtime"
            )
            cur.execute(
                sql.SQL("COMMENT ON DATABASE cris_erp_local IS {}").format(sql.Literal(marker))
            )
            oid = cur.execute(
                "SELECT oid FROM pg_database WHERE datname='cris_erp_local'"
            ).fetchone()[0]
    (ROOT / "oid").write_text(str(oid))
    with psycopg.connect(host=HOST, port=PORT, dbname=DB, user=OWNER) as db:
        db.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        db.execute("CREATE SCHEMA cris_auth AUTHORIZATION cris_local_migrator")
        db.execute("CREATE SCHEMA cris_erp AUTHORIZATION cris_local_migrator")
    configure(MIGRATOR)
    os.environ.update(MIGRATION_DATABASE_URL=url(MIGRATOR), CRIS_LOCAL_BOOTSTRAP="1")
    for revision in ("0007_drawing_file_decisions", REVISION):
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision], cwd=BACKEND, check=True
        )
    engine = create_engine(url(MIGRATOR), hide_parameters=True)
    with engine.begin() as connection:
        verify_target(connection)
        revision = connection.exec_driver_sql("TABLE cris_auth.alembic_version").scalars().all()
        if revision != [REVISION]:
            raise RuntimeError("Local migrations did not finish")
        privilege_file = BACKEND / "sql" / "production_0008_privileges.sql"
        for stmt in re.findall(r"^GRANT [^;]+;", privilege_file.read_text(), re.MULTILINE):
            if stmt.rstrip().endswith(" TO cris_erp_runtime;"):
                connection.exec_driver_sql(stmt.replace("cris_erp_runtime", RUNTIME))
    password = secrets.token_urlsafe(24)
    with Session(engine) as db:
        verify_target(db.connection())
        bootstrap(db, None, "Local ERP Admin", password, username="local.admin")
    (ROOT / "admin.json").write_text(json.dumps({"username": "local.admin", "password": password}))
    (ROOT / "cad").mkdir(mode=0o700)
    (ROOT / "throttle-key").write_text(secrets.token_urlsafe(48))
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "365",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            str(ROOT / "tls-key.pem"),
            "-out",
            str(ROOT / "tls-cert.pem"),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"Local revision {REVISION}. Admin credentials in {ROOT / 'admin.json'}.")


def serve(dist):
    import uvicorn
    from starlette.staticfiles import StaticFiles

    if (dist / "cris-build-mode.txt").read_text() != "real":
        raise RuntimeError("Build the frontend in real mode first")
    start_database()
    configure(MIGRATOR)
    with create_engine(url(MIGRATOR), hide_parameters=True).connect() as connection:
        verify_target(connection)
        if connection.exec_driver_sql("TABLE cris_auth.alembic_version").scalars().all() != [
            REVISION
        ]:
            raise RuntimeError("Local database revision mismatch")
    configure(RUNTIME)
    from app.config import Settings

    settings_keys = {name.upper() for name in Settings.model_fields}
    for name in tuple(os.environ):
        if name.upper() in settings_keys:
            os.environ.pop(name)
    os.environ.update(
        CRIS_DISABLE_DOTENV="1",
        APP_ENV="development",
        DATABASE_URL=url(RUNTIME),
        PUBLIC_APP_ORIGIN=ORIGIN,
        AUTH_THROTTLE_HMAC_KEY=(ROOT / "throttle-key").read_text(),
        CORS_ORIGINS="[]",
        CAD_STORAGE_BACKEND="local",
        PRIVATE_CAD_ENABLED="true",
        PRIVATE_STORAGE_DIR=str(ROOT / "cad"),
        SMTP_HOST="",
        MAIL_FROM="",
    )
    from app.main import app

    with app.state.session_factory.kw["bind"].connect() as connection:
        verify_target(connection, RUNTIME)
    app.mount("/", StaticFiles(directory=dist, html=True))
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=5443,
        ssl_certfile=str(ROOT / "tls-cert.pem"),
        ssl_keyfile=str(ROOT / "tls-key.pem"),
        timeout_graceful_shutdown=5,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["init", "serve"])
    parser.add_argument("--dist", type=Path, default=BACKEND.parent / "frontend" / "dist")
    args = parser.parse_args()
    os.umask(0o077)
    if ROOT.parent.is_symlink() or ROOT.is_symlink():
        raise RuntimeError("Local development paths cannot be symbolic links")
    for name in tuple(os.environ):
        if name.startswith("PG"):
            os.environ.pop(name)
    if args.action == "init":
        initialize()
    else:
        serve(args.dist)


if __name__ == "__main__":
    main()
