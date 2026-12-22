"""Same-origin production entry point behind company Access and Tunnel."""

import os
from pathlib import Path

from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from app.main import app

origin = "https://erp.crisgroup.co.in"
settings = app.state.settings
if settings.app_env != "production" or settings.public_app_origin != origin:
    raise RuntimeError("Production mode and exact ERP origin are required")
if not settings.auth_throttle_hmac_key:
    raise RuntimeError("Production authentication must be configured")
root = Path(os.environ["CRIS_STATIC_DIR"]).resolve(strict=True)
marker = root / "cris-build-mode.txt"
if not (root / "index.html").is_file() or not marker.is_file() or marker.read_text() != "real":
    raise RuntimeError("A compiled real-mode frontend is required")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["erp.crisgroup.co.in"])
app.mount("/", StaticFiles(directory=root, html=True), name="frontend")
