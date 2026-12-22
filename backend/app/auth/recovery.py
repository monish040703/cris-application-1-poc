"""Single-use recovery with generic responses and bounded SMTP delivery."""

import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.audit import record_event
from app.auth.models import PasswordResetToken, User
from app.auth.service import update_password
from app.auth.sessions import digest, new_token, utcnow
from app.auth.throttle import throttle


def mail_available(settings):
    return bool(settings.smtp_host and settings.mail_from)


def send_recovery(settings, email, token):
    """Loopback mail sink in dev; STARTTLS required for non-loopback SMTP."""
    message = EmailMessage()
    message["Subject"] = "CRIS account recovery"
    message["From"] = settings.mail_from
    message["To"] = email
    message.set_content(
        "Use this single-use link within 30 minutes. If you did not request it, ignore it.\n"
        f"{settings.public_app_origin}/reset-password#token={token}\n"
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5) as smtp:
        if settings.smtp_host not in {"127.0.0.1", "localhost", "::1"}:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            if not settings.smtp_password:
                raise RuntimeError("SMTP credentials incomplete")
            smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        smtp.send_message(message)


def request_recovery(db, payload, request, settings):
    if not mail_available(settings):
        raise HTTPException(503, "Recovery delivery is not configured")
    now = utcnow()
    throttle(
        db, settings, request, "recovery-request", payload.email, now, account_limit=5, ip_limit=30
    )
    user = db.scalar(select(User).where(User.normalized_email == payload.email))
    token = None
    if user and user.active:
        token = new_token()
        db.add(
            PasswordResetToken(
                id=uuid4(),
                user_id=user.id,
                token_hash=digest(token),
                created_at=now,
                expires_at=now + timedelta(minutes=30),
            )
        )
    record_event(
        db,
        actor_id=None,
        action="recovery.requested",
        target_type="authentication",
        target_id=None,
        at=now,
    )
    db.commit()
    if token:
        try:
            send_recovery(settings, user.normalized_email, token)
        except (OSError, smtplib.SMTPException, RuntimeError):
            # Never log SMTP exception text: it may contain addresses or the token.
            record_event(
                db,
                actor_id=None,
                action="recovery.delivery_failed",
                target_type="authentication",
                target_id=None,
                at=utcnow(),
                outcome="failed",
            )
            db.commit()
    return {"message": "If the account is eligible, recovery instructions will be sent."}


def confirm_recovery(db, prelogin, payload, request, settings):
    now = utcnow()
    throttle(
        db, settings, request, "recovery-confirm", "anonymous", now, account_limit=300, ip_limit=30
    )
    token_hash = digest(payload.token.get_secret_value())
    # Discover identity without a lock, then consistently lock user before reset rows.
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))
    user = db.scalar(select(User).where(User.id == row.user_id).with_for_update()) if row else None
    if row:
        row = db.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.id == row.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    if not row or row.used_at or now >= row.expires_at or not user or not user.active:
        record_event(
            db,
            actor_id=None,
            action="recovery.rejected",
            target_type="authentication",
            target_id=None,
            at=now,
            outcome="denied",
        )
        db.commit()
        raise HTTPException(400, "Invalid or expired recovery request")
    try:
        update_password(db, user, payload.new_password.get_secret_value(), now)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    prelogin.revoked_at = now
    record_event(
        db,
        actor_id=user.id,
        action="password.recovered",
        target_type="user",
        target_id=user.id,
        at=now,
    )
    db.commit()
