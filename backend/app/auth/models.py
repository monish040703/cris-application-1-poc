"""Identity/session tables in the separately approved cris_auth schema."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

SCHEMA = "cris_auth"


def user_fk():
    return ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "normalized_email = lower(btrim(normalized_email))", name="email_normalized"
        ),
        CheckConstraint("username ~ '^[a-z0-9][a-z0-9._-]{2,63}$'", name="username_normalized"),
        CheckConstraint("auth_version >= 1 AND version >= 1", name="positive_versions"),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        default=lambda ctx: "legacy-" + ctx.get_current_parameters()["id"].hex,
    )
    normalized_email: Mapped[str | None] = mapped_column(String(254), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(512))
    active: Mapped[bool] = mapped_column(default=True)
    must_change_password: Mapped[bool] = mapped_column(default=True)
    auth_version: Mapped[int] = mapped_column(default=1)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="token_digest_length"),
        CheckConstraint("octet_length(csrf_token_hash) = 32", name="csrf_digest_length"),
        CheckConstraint(
            "(kind = 'prelogin' AND user_id IS NULL AND auth_version IS NULL) OR "
            "(kind = 'authenticated' AND user_id IS NOT NULL AND auth_version >= 1)",
            name="kind_identity",
        ),
        CheckConstraint(
            "last_seen_at >= created_at AND absolute_expires_at > created_at "
            "AND last_seen_at <= absolute_expires_at",
            name="session_times",
        ),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    csrf_token_hash: Mapped[bytes] = mapped_column(LargeBinary)
    kind: Mapped[str] = mapped_column(String(20))
    user_id: Mapped[UUID | None] = mapped_column(user_fk(), index=True)
    auth_version: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    reauthenticated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="reset_digest_length"),
        CheckConstraint("expires_at > created_at", name="reset_expiry"),
        CheckConstraint("used_at IS NULL OR used_at >= created_at", name="reset_used_time"),
        UniqueConstraint("token_hash"),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(user_fk(), index=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ThrottleBucket(Base):
    __tablename__ = "auth_throttle_buckets"
    __table_args__ = (
        CheckConstraint("failure_count >= 0", name="nonnegative_attempts"),
        {"schema": SCHEMA},
    )
    key: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    failure_count: Mapped[int]
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
