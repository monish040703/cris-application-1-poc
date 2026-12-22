"""Take a paired backup in an approved maintenance window with ERP writers stopped."""

import argparse
import hashlib
import json
import os
import subprocess
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

REQUIRED_REVISION = "0008_employee_usernames"

PG_TARGET = (
    "-h",
    "127.0.0.1",
    "-p",
    "5432",
    "-d",
    "cris_erp_production",
    "-U",
    "cris_erp_backup",
    "-w",
)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def archive_files(source, target):
    if not source.is_dir() or source.is_symlink() or source.is_junction():
        raise ValueError("CAD root is missing or redirected")
    with tarfile.open(target, "x:gz") as archive:

        def visit(directory):
            for path in sorted(directory.iterdir()):
                if path.is_symlink() or path.is_junction():
                    raise ValueError("Unexpected CAD symlink or junction")
                if path.is_dir():
                    visit(path)
                elif path.is_file():
                    archive.add(path, arcname=path.relative_to(source), recursive=False)
                else:
                    raise ValueError("Unexpected non-regular CAD entry")

        visit(source)


def verify_cad_archive(manifest, archive_path):
    expected = {}
    for line in manifest.splitlines():
        file_id, size, checksum = line.split("|")
        if str(UUID(file_id)) != file_id or file_id in expected:
            raise ValueError("Invalid CAD manifest")
        expected[file_id] = (int(size), checksum)
    seen = set()
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive:
            if member.name in seen:
                raise ValueError("Duplicate CAD archive member")
            seen.add(member.name)
            details = expected.pop(member.name, None)
            if details is None:
                continue
            if not member.isfile() or member.size != details[0]:
                raise ValueError("Invalid archived drawing")
            with archive.extractfile(member) as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != details[1]:
                    raise ValueError("Archived drawing checksum mismatch")
    if expected:
        raise ValueError("CAD backup is missing referenced drawings")


def backup(args):
    if (
        not args.passfile.is_file()
        or not args.backups.is_dir()
        or not args.cad.is_dir()
    ):
        raise ValueError("Backup paths are unavailable")
    if args.backups.resolve().is_relative_to(args.cad.resolve()):
        raise ValueError("Backup destination cannot be inside CAD storage")

    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("PG")
    }
    env.update(
        PGPASSFILE=str(args.passfile), PGHOSTADDR="127.0.0.1", PGCONNECT_TIMEOUT="5"
    )

    def run(tool, *options, capture=False):
        return subprocess.run(
            [str(args.pg_bin / (tool + ".exe")), *options],
            env=env,
            check=True,
            capture_output=capture,
            text=True,
        ).stdout

    check = run(
        "psql",
        *PG_TARGET,
        "-XAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        "BEGIN READ ONLY",
        "-c",
        "SELECT current_database(),current_user,session_user,host(inet_server_addr()),"
        "inet_server_port(),pg_get_userbyid(datdba),shobj_description(oid,'pg_database'),"
        "(SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
        "AND pid<>pg_backend_pid()) FROM pg_database WHERE datname=current_database()",
        "-c",
        "TABLE cris_auth.alembic_version",
        "-c",
        "ROLLBACK",
        capture=True,
    )
    expected = (
        f"cris_erp_production|cris_erp_backup|cris_erp_backup|127.0.0.1|5432|"
        f"{args.owner}|{args.marker}|0"
    )
    if check.splitlines() != [
        "BEGIN",
        expected,
        REQUIRED_REVISION,
        "ROLLBACK",
    ]:
        raise ValueError(
            "Unexpected backup target, revision or active database sessions"
        )

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output = args.backups / f"cris-{stamp}-{uuid4().hex[:8]}"
    output.mkdir()
    database, cad = output / "postgres.dump", output / "cad.tar.gz"
    run("pg_dump", *PG_TARGET, "--format=custom", "--file", str(database))
    run("pg_restore", "--list", str(database), capture=True)
    run("pg_restore", "--file", os.devnull, str(database))
    manifest = run(
        "psql",
        *PG_TARGET,
        "-XAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        "SELECT id,size,encode(sha256,'hex') FROM cris_erp.drawing_files ORDER BY id",
        capture=True,
    )
    manifest_path = output / "cad-manifest.txt"
    manifest_path.write_text(manifest, encoding="utf-8")
    archive_files(args.cad, cad)
    verify_cad_archive(manifest, cad)
    hashes = {item.name: digest(item) for item in (database, cad, manifest_path)}
    (output / "complete.json").write_text(
        json.dumps(hashes, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Paired backup complete: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for field in ("pg-bin", "passfile", "cad", "backups"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--marker", required=True)
    backup(parser.parse_args())
