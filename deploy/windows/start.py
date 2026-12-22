"""Windows SCM child. Load private settings before importing the ASGI app."""

import json
import os
import sys
from pathlib import Path

ENV_KEYS = {
    "APP_ENV",
    "PUBLIC_APP_ORIGIN",
    "CRIS_STATIC_DIR",
    "DATABASE_URL",
    "PGPASSFILE",
    "AUTH_THROTTLE_HMAC_KEY",
    "PRIVATE_CAD_ENABLED",
    "CAD_STORAGE_BACKEND",
    "WINDOWS_SMB_ROOT",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "MAIL_FROM",
}
REQUIRED = {
    "APP_ENV",
    "PUBLIC_APP_ORIGIN",
    "CRIS_STATIC_DIR",
    "DATABASE_URL",
    "PGPASSFILE",
    "AUTH_THROTTLE_HMAC_KEY",
    "PRIVATE_CAD_ENABLED",
}


def read_configuration(path):
    values = json.loads(path.read_text(encoding="utf-8-sig"))
    if (
        not isinstance(values, dict)
        or not REQUIRED <= values.keys() <= ENV_KEYS
        or any(
            not isinstance(value, str) or not value or "REPLACE_" in value
            for value in values.values()
        )
        or values["APP_ENV"] != "production"
        or values["PRIVATE_CAD_ENABLED"] not in {"true", "false"}
        or (
            values["PRIVATE_CAD_ENABLED"] == "true"
            and (
                values.get("CAD_STORAGE_BACKEND") != "windows-smb"
                or not values.get("WINDOWS_SMB_ROOT")
            )
        )
        or not Path(values["PGPASSFILE"]).is_file()
    ):
        raise ValueError("Invalid or incomplete Windows runtime configuration")
    return values


def main():
    import uvicorn

    try:
        values = read_configuration(Path(sys.argv[1]))
    except (IndexError, TypeError, ValueError, OSError):
        raise SystemExit(
            "Invalid Windows runtime configuration. Check the private file."
        ) from None

    for key in tuple(os.environ):
        if key.upper().startswith("PG") or key.upper() in ENV_KEYS:
            del os.environ[key]
    os.environ.update(values)
    uvicorn.run("app.production:app", host="127.0.0.1", port=8000, proxy_headers=False)


if __name__ == "__main__":
    main()
