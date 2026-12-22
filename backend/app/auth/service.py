"""Transactional login/password services. No caller-supplied actor identity."""

import secrets

from fastapi import HTTPException
from sqlalchemy import select, update

from app.audit import record_event
from app.auth.models import PasswordResetToken, User
from app.auth.passwords import hash_password, needs_rehash, verify_password
from app.auth.sessions import create_session, revoke_sessions, utcnow
from app.auth.throttle import reset_account_failures, throttle

# Same Argon2 work for unknown identities. This is a random dummy hash, not an account.
DUMMY_HASH = hash_password("dummy-not-a-login-credential-" + secrets.token_hex(16))


def record_failure(db, user, now, action):
    record_event(
        db,
        actor_id=None,
        action=action,
        target_type="authentication",
        target_id=None,
        at=now,
        outcome="denied",
    )
    db.commit()
    raise HTTPException(401, "Invalid credentials")


def login(db, old_session, payload, request, settings):
    now = utcnow()
    identifier = payload.username or payload.email
    column = User.username if payload.username else User.normalized_email
    lookup = select(User).where(column == identifier)
    if payload.email:
        lookup = lookup.where(User.username.startswith("legacy-"))
    user = db.scalar(lookup.with_for_update())
    account = (user.username or user.normalized_email) if user else identifier
    throttle(db, settings, request, "login", account, now)
    valid = verify_password(
        user.password_hash if user else DUMMY_HASH, payload.password.get_secret_value()
    )
    if user is None or not valid or not user.active:
        record_failure(db, user, now, "login.failed")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password.get_secret_value())
    reset_account_failures(db, settings, "login", account)
    old_session.revoked_at = now
    row, token, csrf = create_session(db, now, user)
    record_event(
        db,
        actor_id=user.id,
        action="login.succeeded",
        target_type="session",
        target_id=row.id,
        at=now,
    )
    db.commit()
    return user, token, csrf


def reauthenticate(identity, password, request, settings):
    db, user, row = identity.db, identity.user, identity.session
    now = utcnow()
    throttle(db, settings, request, "reauthenticate", str(user.id), now)
    locked = db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        not locked.active
        or locked.auth_version != row.auth_version
        or not verify_password(locked.password_hash, password)
    ):
        record_failure(db, user, now, "reauthenticate.failed")
    row.revoked_at = now
    replacement, token, csrf = create_session(db, now, locked, row.absolute_expires_at)
    record_event(
        db,
        actor_id=user.id,
        action="session.reauthenticated",
        target_type="session",
        target_id=replacement.id,
        at=now,
    )
    db.commit()
    return token, csrf


def update_password(db, user, password, now, *, must_change=False):
    user.password_hash = hash_password(password)
    user.must_change_password = must_change
    user.auth_version += 1
    user.version += 1
    user.updated_at = now
    revoke_sessions(db, user.id, now)
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )


def change_password(identity, payload, request, settings):
    db, row = identity.db, identity.session
    now = utcnow()
    throttle(db, settings, request, "change-password", str(identity.user.id), now)
    user = db.scalar(
        select(User)
        .where(User.id == identity.user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        not user.active
        or user.auth_version != row.auth_version
        or not verify_password(
            user.password_hash,
            payload.password.get_secret_value(),
        )
    ):
        record_failure(db, user, now, "password.change.failed")
    password = payload.new_password.get_secret_value()
    if verify_password(user.password_hash, password):
        raise HTTPException(422, "Choose a different password")
    try:
        update_password(db, user, password, now)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    record_event(
        db,
        actor_id=user.id,
        action="password.changed",
        target_type="user",
        target_id=user.id,
        at=now,
    )
    db.commit()
