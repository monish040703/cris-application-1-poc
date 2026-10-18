"""Migration scaffolding only. Execution requires separate future authorization."""

import os

from sqlalchemy import create_engine, pool

from alembic import context
from app.config import validate_database_url
from app.models import Base

target_metadata = Base.metadata


def migration_url() -> str:
    value = os.environ.get("MIGRATION_DATABASE_URL", "")
    try:
        return validate_database_url(value)
    except ValueError:
        raise RuntimeError("A valid isolated MIGRATION_DATABASE_URL is required") from None


def run_migrations_offline() -> None:
    context.configure(
        url=migration_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(migration_url(), poolclass=pool.NullPool, hide_parameters=True)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
