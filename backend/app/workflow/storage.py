"""Private local development storage; hosted durable storage needs its own approval."""

import hashlib
import hmac
import os
import stat
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException

EXTENSIONS = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "dwg": "application/octet-stream",
    "dxf": "application/octet-stream",
    "step": "application/octet-stream",
    "stp": "application/octet-stream",
    "stf": "application/octet-stream",
}


def validate_filename(name):
    if (
        not name
        or len(name) > 200
        or Path(name).name != name
        or "\\" in name
        or any(ord(c) < 32 for c in name)
    ):
        raise HTTPException(422, "Use a simple drawing filename")
    extension = name.rsplit(".", 1)[-1].lower()
    if extension not in EXTENSIONS:
        raise HTTPException(422, "Unsupported drawing format")
    return EXTENSIONS[extension]


def validate_signature(content_type, prefix):
    signatures = {
        "application/pdf": prefix.startswith(b"%PDF-"),
        "image/png": prefix.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/jpeg": prefix.startswith(b"\xff\xd8\xff"),
    }
    if content_type in signatures and not signatures[content_type]:
        raise HTTPException(422, "The file content does not match its drawing format")


def storage_path(settings, file_id):
    UUID(str(file_id))
    root = Path(settings.private_storage_dir)
    project = Path(__file__).resolve().parents[3]
    if (
        root == project
        or root.is_relative_to(project / "frontend")
        or root.is_relative_to(project / "backend" / "app")
    ):
        raise HTTPException(503, "Private files cannot be stored in source/public directories")
    if not root.is_absolute() or any(p.is_symlink() for p in [root, *root.parents]):
        raise HTTPException(503, "Private storage is not safely configured")
    return root / str(file_id)


def private_directory(settings, file_id, *, create=False):
    if settings is None or settings.private_cad_enabled is not True:
        raise HTTPException(409, "Connected drawing storage is not enabled")
    path = storage_path(settings, file_id)
    try:
        if create:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        parent = path.parent.stat(follow_symlinks=False)
    except OSError:
        raise HTTPException(503, "Private drawing storage is unavailable") from None
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
        raise HTTPException(503, "Private drawing directory must be owned by the service")
    return path


def open_upload(settings, file_id):
    if settings.private_cad_enabled is not True:
        raise HTTPException(409, "Connected drawing storage is not enabled")
    if getattr(settings, "cad_storage_backend", "local") == "windows-smb":
        from app.workflow.windows_storage import open_smb

        return open_smb(settings, file_id, write=True), None
    path = private_directory(settings, file_id, create=True)
    stream = os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")
    return stream, path


def open_verified(settings, file):
    if settings is None or settings.private_cad_enabled is not True:
        raise HTTPException(409, "Connected drawing storage is not enabled")
    smb = getattr(settings, "cad_storage_backend", "local") == "windows-smb"
    try:
        if smb:
            from app.workflow.windows_storage import open_smb

            stream = open_smb(settings, file.id)
        else:
            path = private_directory(settings, file.id)
            stream = os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb")
    except OSError:
        raise HTTPException(503 if smb else 404, "Drawing storage unavailable") from None
    try:
        stored = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(stored.st_mode)
            or (not smb and (stored.st_uid != os.geteuid() or stored.st_mode & 0o077))
            or (not smb and stored.st_nlink != 1)
            or not 0 < file.size <= settings.drawing_max_bytes
            or stored.st_size != file.size
        ):
            raise HTTPException(409, "Drawing integrity check failed")
        if not hmac.compare_digest(hashlib.file_digest(stream, "sha256").digest(), file.sha256):
            raise HTTPException(409, "Drawing integrity check failed")
        stream.seek(0)
        return stream
    except OSError:
        stream.close()
        raise HTTPException(503, "Drawing storage unavailable") from None
    except BaseException:
        stream.close()
        raise
