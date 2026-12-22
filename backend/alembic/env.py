"""Migration scaffolding only. Execution requires separate future authorization."""

import os

from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

from alembic import context
from app import (
    audit,  # noqa: F401
    local_target,
)
from app import production_migration as production
from app import username_rehearsal as username
from app.auth import models as auth_models  # noqa: F401
from app.concurrency_target import (
    CLOSURE_REVISION,
    DRAWING_FILES_REVISION,
    FITTER_REVISION,
    IDENTITY_SQL,
    MIGRATOR,
    REVISION,
    RUN_ID,
    START_REVISION,
    TARGET,
    marker,
    verify_identity,
    verify_rehearsal,
)
from app.config import validate_database_url
from app.models import Base
from app.rbac import models as rbac_models  # noqa: F401
from app.workflow import models as workflow_models  # noqa: F401

target_metadata = Base.metadata
ERP_DEV_TARGET = ("127.0.0.1", 5432, "cris_erp_dev")
ERP_DEV_MIGRATOR = "cris_erp_dev_migrator"
ISOLATED_TARGETS = {
    ("127.0.0.1", 55432, "cris_application_1_poc_dev"),
    ("127.0.0.1", 55432, "cris_application_1_poc_test"),
}


def migration_url() -> str:
    value = os.environ.get("MIGRATION_DATABASE_URL", "")
    try:
        validated = validate_database_url(value)
        url = make_url(validated)
        target = (url.host, url.port, url.database)
        if target == production.PRODUCTION_TARGET:
            production.production_url(validated)
        elif target == ERP_DEV_TARGET:
            if url.username != ERP_DEV_MIGRATOR or url.query:
                raise ValueError("Unapproved development migration identity or URL options")
        elif target == local_target.TARGET:
            if url.username != local_target.MIGRATOR or url.query or url.password is not None:
                raise ValueError("Unapproved local migration identity or URL options")
        elif target == username.TARGET:
            if url.username != MIGRATOR or url.query or url.password is not None:
                raise ValueError("Unapproved username rehearsal identity or URL options")
        elif target == TARGET:
            if url.username != MIGRATOR or url.query or url.password is not None:
                raise ValueError("Unapproved disposable migration identity or URL options")
        elif target not in ISOLATED_TARGETS:
            raise ValueError("Unapproved migration target")
        return validated
    except ValueError:
        raise RuntimeError("A valid isolated MIGRATION_DATABASE_URL is required") from None


def run_migrations_offline() -> None:
    context.configure(
        url=migration_url(),
        target_metadata=target_metadata,
        version_table_schema="cris_auth",
        include_schemas=True,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def approved_upgrade(target):
    paths = {
        "CRIS_CONCURRENCY_UPGRADE_0004": (START_REVISION, REVISION),
        "CRIS_CONCURRENCY_UPGRADE_0005": (REVISION, FITTER_REVISION),
        "CRIS_CONCURRENCY_UPGRADE_0006": (FITTER_REVISION, CLOSURE_REVISION),
        "CRIS_CONCURRENCY_UPGRADE_0007": (CLOSURE_REVISION, DRAWING_FILES_REVISION),
    }
    requested = [flag for flag in paths if flag in os.environ]
    if not requested:
        return None
    if len(requested) != 1:
        raise RuntimeError("Only one exact disposable upgrade may be enabled")
    flag = requested[0]
    source, destination = paths[flag]
    options = context.config.cmd_opts
    command = getattr(options, "cmd", ())
    if (
        os.environ[flag] != "1"
        or target != TARGET
        or os.environ.get("CRIS_CONCURRENCY_RUN_ID") != RUN_ID
        or not command
        or command[0].__name__ != "upgrade"
        or getattr(options, "revision", None) != destination
        or context.get_revision_argument() != destination
    ):
        raise RuntimeError("Only the exact disposable upgrade is permitted")
    return source, destination


def upgrade_populated_target(connection, source=START_REVISION, destination=REVISION):
    with connection.begin():
        verify_rehearsal(connection, MIGRATOR)
        connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        connection.exec_driver_sql("SET LOCAL statement_timeout = '60s'")
        connection.exec_driver_sql("SELECT pg_advisory_xact_lock(16788, 4)")
        owned = connection.exec_driver_sql(
            "SELECT count(*) = 2 FROM pg_namespace WHERE nspname IN ('cris_auth','cris_erp')"
            " AND pg_get_userbyid(nspowner) = current_user"
        ).scalar_one()
        if owned is not True:
            raise RuntimeError("Unexpected application schema ownership")
        connection.exec_driver_sql("LOCK TABLE cris_auth.alembic_version IN ACCESS EXCLUSIVE MODE")
        if destination in {FITTER_REVISION, CLOSURE_REVISION, DRAWING_FILES_REVISION}:
            tables_owned = connection.exec_driver_sql(
                "SELECT count(*) > 0 AND bool_and(pg_get_userbyid(c.relowner) = current_user)"
                " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname IN ('cris_auth','cris_erp') AND c.relkind IN ('r','p')"
            ).scalar_one()
            if tables_owned is not True:
                raise RuntimeError("Unexpected application table ownership")
        version_sql = "SELECT version_num FROM cris_auth.alembic_version"
        if connection.exec_driver_sql(version_sql).scalars().all() != [source]:
            raise RuntimeError(f"Disposable upgrade requires exactly revision {source}")
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table_schema="cris_auth",
            include_schemas=True,
            cris_fitter_upgrade=destination == FITTER_REVISION,
            cris_closure_upgrade=destination == CLOSURE_REVISION,
            cris_drawing_files_upgrade=destination == DRAWING_FILES_REVISION,
        )
        with context.begin_transaction():
            context.run_migrations()
        if connection.exec_driver_sql(version_sql).scalars().all() != [destination]:
            raise RuntimeError("Disposable upgrade did not reach the approved revision")


def run_production_upgrade(url):
    options = context.config.cmd_opts
    command = getattr(options, "cmd", ())
    if (
        os.environ.get("CRIS_PRODUCTION_BOOTSTRAP") != "1"
        or any(key.startswith("CRIS_CONCURRENCY_UPGRADE_") for key in os.environ)
        or not command
        or command[0].__name__ != "upgrade"
        or getattr(options, "revision", None) != production.REQUIRED_REVISION
        or context.get_revision_argument() != production.REQUIRED_REVISION
    ):
        raise RuntimeError("Only the approved literal production bootstrap is permitted")
    data = production.approval()
    production.verify_backup(data)
    engine = create_engine(
        url,
        poolclass=pool.NullPool,
        hide_parameters=True,
        connect_args={"hostaddr": production.PRODUCTION_TARGET[0]},
    )
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
            connection.exec_driver_sql("SET LOCAL statement_timeout = '60s'")
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(27417, 7)")
            production.verify_target(connection, data)
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                version_table_schema="cris_auth",
                include_schemas=True,
                cris_fitter_upgrade=True,
                cris_closure_upgrade=True,
                cris_drawing_files_upgrade=True,
                cris_employee_usernames_upgrade=True,
            )
            with context.begin_transaction():
                context.run_migrations()
            if connection.exec_driver_sql(
                "SELECT version_num FROM cris_auth.alembic_version"
            ).scalars().all() != [production.REQUIRED_REVISION]:
                raise RuntimeError("Production bootstrap did not reach the approved revision")
    finally:
        engine.dispose()


def run_username_upgrade(url, target=username, *, opt_in="CRIS_USERNAME_REHEARSAL"):
    options = context.config.cmd_opts
    command = getattr(options, "cmd", ())
    destination = getattr(options, "revision", None)
    if (
        os.environ.get(opt_in) != "1"
        or not command
        or command[0].__name__ != "upgrade"
        or destination not in {DRAWING_FILES_REVISION, target.REVISION}
        or context.get_revision_argument() != destination
        or any(os.environ.get(key) for key in ("PGSERVICE", "PGSERVICEFILE", "PGOPTIONS"))
    ):
        raise RuntimeError("Only an explicit username rehearsal upgrade is allowed")
    engine = create_engine(
        url,
        poolclass=pool.NullPool,
        hide_parameters=True,
        connect_args={"hostaddr": target.TARGET[0]},
    )
    try:
        with engine.begin() as connection:
            target.verify_target(connection)
            connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(27418, 8)")
            if (
                connection.exec_driver_sql("""
                SELECT count(*)=2 FROM pg_namespace WHERE nspname IN ('cris_auth','cris_erp')
                  AND pg_get_userbyid(nspowner)=current_user
                """).scalar_one()
                is not True
            ):
                raise RuntimeError("Unexpected username rehearsal schema ownership")
            version_sql = "SELECT version_num FROM cris_auth.alembic_version"
            if destination == DRAWING_FILES_REVISION:
                if connection.exec_driver_sql("""
                    SELECT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n
                     ON n.oid=c.relnamespace WHERE n.nspname IN ('cris_auth','cris_erp'))
                    """).scalar_one():
                    raise RuntimeError("Username rehearsal bootstrap requires empty schemas")
            else:
                connection.exec_driver_sql(
                    "LOCK TABLE cris_auth.alembic_version IN ACCESS EXCLUSIVE MODE"
                )
                if connection.exec_driver_sql(version_sql).scalars().all() != [
                    DRAWING_FILES_REVISION
                ]:
                    raise RuntimeError("Username rehearsal requires sole revision 0007")
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                version_table_schema="cris_auth",
                include_schemas=True,
                cris_fitter_upgrade=True,
                cris_closure_upgrade=True,
                cris_drawing_files_upgrade=True,
                cris_employee_usernames_upgrade=destination == target.REVISION,
            )
            with context.begin_transaction():
                context.run_migrations()
            if connection.exec_driver_sql(version_sql).scalars().all() != [destination]:
                raise RuntimeError("Unexpected username rehearsal revision after upgrade")
    finally:
        engine.dispose()


def run_migrations_online() -> None:
    url = make_url(migration_url())
    target = (url.host, url.port, url.database)
    if target == local_target.TARGET:
        if "CRIS_PRODUCTION_BOOTSTRAP" in os.environ or "CRIS_USERNAME_REHEARSAL" in os.environ:
            raise RuntimeError("Conflicting local migration flags")
        run_username_upgrade(url, local_target, opt_in="CRIS_LOCAL_BOOTSTRAP")
        return
    if "CRIS_LOCAL_BOOTSTRAP" in os.environ:
        raise RuntimeError("Local migration approval cannot be used on another database")
    if target == username.TARGET:
        if "CRIS_PRODUCTION_BOOTSTRAP" in os.environ:
            raise RuntimeError("Production approval cannot be used on any other target")
        run_username_upgrade(url)
        return
    if "CRIS_USERNAME_REHEARSAL" in os.environ:
        raise RuntimeError("Username rehearsal opt-in cannot target any other database")
    if target == production.PRODUCTION_TARGET:
        run_production_upgrade(url)
        return
    if "CRIS_PRODUCTION_BOOTSTRAP" in os.environ:
        raise RuntimeError("Production approval cannot be used on any other target")
    upgrade = approved_upgrade(target)
    erp_dev = target == ERP_DEV_TARGET
    run_marker = marker(os.environ.get("CRIS_CONCURRENCY_RUN_ID", "")) if target == TARGET else None
    engine = create_engine(
        url,
        poolclass=pool.NullPool,
        hide_parameters=True,
        connect_args={"hostaddr": url.host} if erp_dev or run_marker else {},
    )
    try:
        with engine.connect() as connection:
            if upgrade:
                upgrade_populated_target(connection, *upgrade)
                return
            if run_marker:
                with connection.begin():
                    connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                    verify_identity(
                        connection.exec_driver_sql(IDENTITY_SQL).one(), MIGRATOR, run_marker
                    )
                    empty = connection.exec_driver_sql(
                        "SELECT count(*) = 2 FROM pg_namespace"
                        " WHERE nspname IN ('cris_auth','cris_erp')"
                        " AND pg_get_userbyid(nspowner) = current_user"
                        " AND NOT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n"
                        " ON n.oid = c.relnamespace WHERE n.nspname IN ('cris_auth','cris_erp'))"
                    ).scalar_one()
                    if empty is not True:
                        raise RuntimeError("Disposable migration requires two empty owned schemas")
            if erp_dev:
                with connection.begin():
                    target_ok = connection.exec_driver_sql(
                        "SELECT current_database() = 'cris_erp_dev'"
                        " AND current_user = 'cris_erp_dev_migrator'"
                        " AND session_user = 'cris_erp_dev_migrator'"
                        " AND inet_server_addr() = '127.0.0.1'::inet"
                        " AND inet_server_port() = 5432"
                        " AND current_setting('server_version_num')::int = 170011"
                        " AND NOT pg_is_in_recovery()"
                    ).scalar_one()
                    if target_ok is not True:
                        raise RuntimeError(
                            "Connected database failed development migration preflight"
                        )
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                version_table_schema="cris_auth",
                include_schemas=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
