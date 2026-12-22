"""Shared PostgreSQL attempt counters; no process-local security decisions."""

import hashlib
import hmac
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.auth.models import ThrottleBucket

WINDOW = timedelta(minutes=15)


def bucket_key(secret: str, purpose: str, identity: str):
    return hmac.digest(secret.encode(), f"{purpose}\0{identity}".encode(), hashlib.sha256)


def count_attempt(db, secret, purpose, identity, limit, now):
    """Call account then IP in a consistent order. Commit denial counters explicitly."""
    key = bucket_key(secret, purpose, identity)
    db.execute(
        insert(ThrottleBucket)
        .values(
            key=key,
            window_start=now,
            failure_count=0,
            updated_at=now,
        )
        .on_conflict_do_nothing(index_elements=[ThrottleBucket.key])
    )
    row = db.scalar(select(ThrottleBucket).where(ThrottleBucket.key == key).with_for_update())
    if row.blocked_until and now < row.blocked_until:
        return False
    if now >= row.window_start + WINDOW:
        row.window_start, row.failure_count, row.blocked_until = now, 0, None
    row.failure_count += 1
    row.updated_at = now
    if row.failure_count > limit:
        row.blocked_until = now + WINDOW
        return False
    return True


def throttle(db, settings, request, purpose, identity, now, account_limit=5, ip_limit=30):
    # Ignore forwarded headers: deployment proxy trust must be reviewed before release.
    ip = request.client.host if request.client else "unknown"
    secret = settings.auth_throttle_hmac_key.get_secret_value()
    account_ok = count_attempt(db, secret, purpose + ":account", identity, account_limit, now)
    ip_ok = count_attempt(db, secret, purpose + ":ip", ip, ip_limit, now)
    if not (account_ok and ip_ok):
        from app.audit import record_event

        record_event(
            db,
            actor_id=None,
            action=f"{purpose}.throttled",
            outcome="denied",
            target_type="authentication",
            target_id=None,
            at=now,
        )
        db.commit()
        raise HTTPException(429, "Try again later", headers={"Retry-After": "900"})


def reset_account_failures(db, settings, purpose, identity):
    """Successful login clears only this account bucket, never the shared IP limit."""
    from sqlalchemy import update

    key = bucket_key(
        settings.auth_throttle_hmac_key.get_secret_value(), purpose + ":account", identity
    )
    db.execute(
        update(ThrottleBucket)
        .where(ThrottleBucket.key == key)
        .values(
            failure_count=0,
            blocked_until=None,
        )
    )
