"""Exercise Alembic target checks without a PostgreSQL connection."""

import runpy
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from alembic import context

ENV = Path(__file__).parents[1] / "alembic/env.py"
DEV = "postgresql+psycopg://cris_erp_dev_migrator@127.0.0.1:5432/cris_erp_dev"


def load_env(monkeypatch):
    for name in ("configure", "begin_transaction", "run_migrations"):
        monkeypatch.setattr(context, name, MagicMock(), raising=False)
    monkeypatch.setattr(context, "is_offline_mode", lambda: True, raising=False)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", DEV)
    return runpy.run_path(str(ENV))


@pytest.mark.parametrize(
    "url",
    [
        DEV.replace("migrator", "runtime"),
        DEV.replace("cris_erp_dev_migrator", "monishlingamt"),
        DEV.replace("127.0.0.1", "localhost"),
        DEV.replace(":5432/", ":55432/"),
        DEV.replace("/cris_erp_dev", "/cris_application_1"),
        DEV + "?hostaddr=127.0.0.2",
        DEV + "?options=-c%20role%3Dsomeone",
    ],
)
def test_new_target_rejects_wrong_identity_host_and_options(monkeypatch, url):
    env = load_env(monkeypatch)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", url)
    with pytest.raises(RuntimeError, match="MIGRATION_DATABASE_URL"):
        env["migration_url"]()


@pytest.mark.parametrize("database", ["cris_application_1_poc_dev", "cris_application_1_poc_test"])
def test_existing_isolated_allowlist_is_preserved(monkeypatch, database):
    env = load_env(monkeypatch)
    url = f"postgresql+psycopg://isolated@127.0.0.1:55432/{database}"
    monkeypatch.setenv("MIGRATION_DATABASE_URL", url)
    assert env["migration_url"]() == url


@pytest.mark.parametrize("target_ok", [True, False])
def test_online_preflight_runs_before_migration_configuration(monkeypatch, target_ok):
    env = load_env(monkeypatch)
    for name in ("configure", "run_migrations"):
        getattr(context, name).reset_mock()
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    connection.exec_driver_sql.return_value.scalar_one.return_value = target_ok
    online = env["run_migrations_online"]
    create_engine = MagicMock(return_value=engine)
    monkeypatch.setitem(online.__globals__, "create_engine", create_engine)
    if target_ok:
        online()
        context.configure.assert_called_once()
        context.run_migrations.assert_called_once()
    else:
        with pytest.raises(RuntimeError, match="preflight"):
            online()
        context.configure.assert_not_called()
        context.run_migrations.assert_not_called()
    assert create_engine.call_args.kwargs["connect_args"] == {"hostaddr": "127.0.0.1"}
    sql = connection.exec_driver_sql.call_args.args[0]
    for expected in ("session_user", "current_user", "current_database()", "170011", "5432"):
        assert expected in sql
    engine.dispose.assert_called_once()


RACE = "postgresql+psycopg://cris_poc_concurrency_migrator@127.0.0.1:55432/cris_application_1_poc_concurrency"


@pytest.mark.parametrize(
    "url",
    [
        RACE.replace("migrator", "runtime"),
        RACE.replace(":55432/", ":5432/"),
        RACE.replace("127.0.0.1", "localhost"),
        RACE + "?options=-c%20role%3Dsomeone",
    ],
)
def test_disposable_allowlist_rejects_mismatches(monkeypatch, url):
    env = load_env(monkeypatch)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", url)
    with pytest.raises(RuntimeError, match="MIGRATION_DATABASE_URL"):
        env["migration_url"]()


@pytest.mark.parametrize("match", [True, False])
def test_disposable_migration_checks_marker_on_actual_connection(monkeypatch, match):
    env = load_env(monkeypatch)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", RACE)
    run_id = "a" * 32
    monkeypatch.setenv("CRIS_CONCURRENCY_RUN_ID", run_id)
    context.configure.reset_mock()
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    connection.exec_driver_sql.return_value.one.return_value = (
        "127.0.0.1",
        55432,
        "cris_application_1_poc_concurrency",
        "cris_poc_concurrency_migrator",
        "cris_poc_concurrency_migrator",
        "170011",
        False,
        "cris_poc_admin",
        "cris-intake-concurrency:" + (run_id if match else "wrong"),
    )
    connection.exec_driver_sql.return_value.scalar_one.return_value = True
    online = env["run_migrations_online"]
    monkeypatch.setitem(online.__globals__, "create_engine", lambda *_, **__: engine)
    if match:
        online()
        context.configure.assert_called_once()
    else:
        with pytest.raises(RuntimeError, match="disposable target"):
            online()
        context.configure.assert_not_called()


def upgrade(*args):
    raise AssertionError("This is a command identity stub, not an Alembic invocation")


@pytest.mark.parametrize(
    ("flag", "url", "revision", "command"),
    [
        ("0", RACE, "0004_production_procurement", upgrade),
        ("1", DEV, "0004_production_procurement", upgrade),
        ("1", RACE, "head", upgrade),
        ("1", RACE, "0003_revised_intake", upgrade),
        ("1", RACE, "0004_production_procurement", runpy.run_path),
    ],
)
def test_populated_upgrade_rejects_other_invocations(monkeypatch, flag, url, revision, command):
    env = load_env(monkeypatch)
    monkeypatch.setenv("CRIS_CONCURRENCY_UPGRADE_0004", flag)
    monkeypatch.setenv("CRIS_CONCURRENCY_RUN_ID", env["RUN_ID"])
    monkeypatch.setenv("MIGRATION_DATABASE_URL", url)
    opts = MagicMock(revision=revision, cmd=(command,))
    monkeypatch.setattr(context, "config", MagicMock(cmd_opts=opts), raising=False)
    engine = MagicMock()
    monkeypatch.setitem(env["run_migrations_online"].__globals__, "create_engine", engine)
    with pytest.raises(RuntimeError, match="exact disposable"):
        env["run_migrations_online"]()
    engine.assert_not_called()


@pytest.mark.parametrize(
    "problem", [None, "oid", "marker", "owner", "revision", "duplicate", "end"]
)
def test_populated_upgrade_checks_catalog_and_revisions(monkeypatch, problem):
    env = load_env(monkeypatch)
    context.configure.reset_mock()
    context.run_migrations.reset_mock()
    conn = MagicMock()
    in_tx = False
    calls = []

    from contextlib import contextmanager

    @contextmanager
    def transaction():
        nonlocal in_tx
        in_tx = True
        try:
            yield
        finally:
            in_tx = False

    conn.begin.side_effect = transaction

    def sql(statement):
        assert in_tx
        calls.append(statement)
        result = MagicMock()
        if statement == env["IDENTITY_SQL"]:
            result.one.return_value = (
                *env["TARGET"],
                env["MIGRATOR"],
                env["MIGRATOR"],
                "170011",
                False,
                "cris_poc_admin",
                "wrong" if problem == "marker" else env["marker"](env["RUN_ID"]),
            )
        elif "SELECT oid" in statement:
            result.scalar_one.return_value = 9 if problem == "oid" else 16788
        elif "pg_namespace" in statement:
            result.scalar_one.return_value = problem != "owner"
        elif "SELECT version_num" in statement:
            if calls.count(statement) == 1:
                result.scalars.return_value.all.return_value = {
                    "revision": [env["REVISION"]],
                    "duplicate": [env["START_REVISION"]] * 2,
                }.get(problem, [env["START_REVISION"]])
            else:
                result.scalars.return_value.all.return_value = [
                    env["START_REVISION"] if problem == "end" else env["REVISION"]
                ]
        return result

    conn.exec_driver_sql.side_effect = sql
    if problem:
        with pytest.raises(RuntimeError):
            env["upgrade_populated_target"](conn)
    else:
        env["upgrade_populated_target"](conn)
    assert context.run_migrations.call_count == int(problem in (None, "end"))
    if problem in (None, "end"):
        assert next(i for i, sql in enumerate(calls) if "LOCK TABLE" in sql) < next(
            i for i, sql in enumerate(calls) if "SELECT version_num" in sql
        )


@pytest.mark.parametrize("revision_number", ["0004", "0005", "0006", "0007"])
def test_populated_upgrade_routes_only_the_approved_invocation(monkeypatch, revision_number):
    env = load_env(monkeypatch)
    monkeypatch.setenv(f"CRIS_CONCURRENCY_UPGRADE_{revision_number}", "1")
    revisions = {
        "0004": (env["START_REVISION"], env["REVISION"]),
        "0005": (env["REVISION"], env["FITTER_REVISION"]),
        "0006": (env["FITTER_REVISION"], env["CLOSURE_REVISION"]),
        "0007": (env["CLOSURE_REVISION"], env["DRAWING_FILES_REVISION"]),
    }[revision_number]
    monkeypatch.setenv("CRIS_CONCURRENCY_RUN_ID", env["RUN_ID"])
    monkeypatch.setenv("MIGRATION_DATABASE_URL", RACE)
    opts = MagicMock(revision=revisions[1], cmd=(upgrade,))
    monkeypatch.setattr(context, "config", MagicMock(cmd_opts=opts), raising=False)
    monkeypatch.setattr(context, "get_revision_argument", lambda: revisions[1], raising=False)
    online = env["run_migrations_online"]
    engine, migrate = MagicMock(), MagicMock()
    monkeypatch.setitem(online.__globals__, "create_engine", engine)
    monkeypatch.setitem(online.__globals__, "upgrade_populated_target", migrate)
    online()
    migrate.assert_called_once_with(
        engine.return_value.connect.return_value.__enter__.return_value,
        *revisions,
    )
    assert engine.call_args.kwargs["connect_args"] == {"hostaddr": "127.0.0.1"}


@pytest.mark.parametrize("reason", ["conflicting", "wrong_marker", "head", "wrong_target"])
@pytest.mark.parametrize(
    "number, destination", [("0005", "FITTER_REVISION"), ("0006", "CLOSURE_REVISION")]
)
def test_later_upgrade_rejects_unapproved_invocations(monkeypatch, reason, number, destination):
    env = load_env(monkeypatch)
    monkeypatch.setenv(f"CRIS_CONCURRENCY_UPGRADE_{number}", "1")
    monkeypatch.setenv(
        "CRIS_CONCURRENCY_RUN_ID", "a" * 32 if reason == "wrong_marker" else env["RUN_ID"]
    )
    if reason == "conflicting":
        monkeypatch.setenv("CRIS_CONCURRENCY_UPGRADE_0004", "1")
    target = env["ERP_DEV_TARGET"] if reason == "wrong_target" else env["TARGET"]
    opts = MagicMock(revision="head" if reason == "head" else env[destination], cmd=(upgrade,))
    monkeypatch.setattr(context, "config", MagicMock(cmd_opts=opts), raising=False)
    with pytest.raises(RuntimeError, match="exact disposable"):
        env["approved_upgrade"](target)


@pytest.mark.parametrize("reason", ["tables", "revision", "end", "accepted"])
@pytest.mark.parametrize(
    ("source_name", "destination_name", "option"),
    [
        ("REVISION", "FITTER_REVISION", "cris_fitter_upgrade"),
        ("FITTER_REVISION", "CLOSURE_REVISION", "cris_closure_upgrade"),
    ],
)
def test_later_upgrade_checks_table_owner_and_exact_revision(
    monkeypatch, reason, source_name, destination_name, option
):
    env = load_env(monkeypatch)
    context.configure.reset_mock()
    context.run_migrations.reset_mock()
    monkeypatch.setitem(
        env["upgrade_populated_target"].__globals__, "verify_rehearsal", MagicMock()
    )
    connection = MagicMock()
    source, destination = env[source_name], env[destination_name]
    reads = iter([[source], [source if reason == "end" else destination]])

    def query(sql):
        result = MagicMock()
        if "bool_and" in sql:
            result.scalar_one.return_value = reason != "tables"
        elif "count(*) = 2" in sql:
            result.scalar_one.return_value = True
        elif "SELECT version_num" in sql:
            result.scalars.return_value.all.return_value = (
                [env["START_REVISION"]] if reason == "revision" else next(reads)
            )
        return result

    connection.exec_driver_sql.side_effect = query
    args = (connection, source, destination)
    if reason == "accepted":
        env["upgrade_populated_target"](*args)
        assert context.configure.call_args.kwargs[option] is True
        context.run_migrations.assert_called_once()
    else:
        with pytest.raises(RuntimeError):
            env["upgrade_populated_target"](*args)
        if reason == "end":
            context.run_migrations.assert_called_once()
        else:
            context.configure.assert_not_called()
            context.run_migrations.assert_not_called()


@pytest.mark.parametrize(
    "revision", ["0005_fitter_tracking", "0006_qc_closure", "0007_drawing_file_decisions"]
)
def test_revision_disallows_unguarded_online_migration(monkeypatch, revision):
    migration = runpy.run_path(str(ENV.parent / f"versions/{revision}.py"))
    op = MagicMock()
    op.get_context.return_value = MagicMock(as_sql=False, opts={})
    monkeypatch.setitem(migration["upgrade"].__globals__, "op", op)
    with pytest.raises(RuntimeError, match="requires"):
        migration["upgrade"]()
    op.execute.assert_not_called()


@pytest.mark.parametrize("target", ["production", "development"])
def test_production_upgrade_flag_cannot_reach_engine_without_approval(monkeypatch, target):
    from app import production_migration as production

    env = load_env(monkeypatch)
    online = env["run_migrations_online"]
    create_engine = MagicMock()
    monkeypatch.setitem(online.__globals__, "create_engine", create_engine)
    if target == "production":
        url = "postgresql+psycopg://cris_erp_migrator@127.0.0.1:5432/cris_erp_production"
        monkeypatch.setenv("MIGRATION_DATABASE_URL", url)
        monkeypatch.setattr(
            context, "get_revision_argument", lambda: production_revision, raising=False
        )
        production_revision = production.REQUIRED_REVISION

        def upgrade():
            pass

        options = MagicMock(cmd=(upgrade,), revision=production_revision)
        monkeypatch.setattr(context, "config", MagicMock(cmd_opts=options), raising=False)
        monkeypatch.delenv("CRIS_PRODUCTION_BOOTSTRAP", raising=False)
        monkeypatch.delenv("CRIS_PRODUCTION_APPROVAL_FILE", raising=False)
        with pytest.raises(RuntimeError, match="literal production bootstrap"):
            online()
        monkeypatch.setenv("CRIS_PRODUCTION_BOOTSTRAP", "1")
        with pytest.raises(RuntimeError, match="approval file"):
            online()
        assert env["migration_url"]() == url
        assert production.PRODUCTION_TARGET[2] == "cris_erp_production"
    else:
        monkeypatch.setenv("CRIS_PRODUCTION_BOOTSTRAP", "1")
        with pytest.raises(RuntimeError, match="any other target"):
            online()
    create_engine.assert_not_called()


def test_approved_production_bootstrap_enables_0008_inside_transaction(monkeypatch):
    from app import production_migration as production

    env = load_env(monkeypatch)
    online = env["run_migrations_online"]
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.exec_driver_sql.return_value.scalars.return_value.all.return_value = [
        production.REQUIRED_REVISION
    ]
    monkeypatch.setitem(online.__globals__, "create_engine", MagicMock(return_value=engine))
    monkeypatch.setenv(
        "MIGRATION_DATABASE_URL",
        "postgresql+psycopg://cris_erp_migrator@127.0.0.1:5432/cris_erp_production",
    )
    monkeypatch.setenv("CRIS_PRODUCTION_BOOTSTRAP", "1")

    def upgrade():
        pass

    options = MagicMock(cmd=(upgrade,), revision="0007_drawing_file_decisions")
    monkeypatch.setattr(context, "config", MagicMock(cmd_opts=options), raising=False)
    monkeypatch.setattr(context, "get_revision_argument", lambda: options.revision, raising=False)
    context.configure.reset_mock()
    context.run_migrations.reset_mock()
    approval_record = {"target_revision": production.REQUIRED_REVISION}
    verify_backup = MagicMock()
    verify_target = MagicMock()
    monkeypatch.setattr(production, "approval", lambda: approval_record)
    monkeypatch.setattr(production, "verify_backup", verify_backup)
    monkeypatch.setattr(production, "verify_target", verify_target)
    with pytest.raises(RuntimeError, match="literal production bootstrap"):
        online()
    verify_backup.assert_not_called()
    options.revision = production.REQUIRED_REVISION
    online()
    verify_backup.assert_called_once_with(approval_record)
    verify_target.assert_called_once_with(connection, approval_record)
    assert context.configure.call_args.kwargs["cris_employee_usernames_upgrade"] is True
    context.run_migrations.assert_called_once()
    engine.dispose.assert_called_once()


def test_local_migration_opt_in_cannot_target_another_database(monkeypatch):
    env = load_env(monkeypatch)
    monkeypatch.setenv("CRIS_LOCAL_BOOTSTRAP", "1")
    with pytest.raises(RuntimeError, match="Local migration approval"):
        env["run_migrations_online"]()
    monkeypatch.setenv(
        "MIGRATION_DATABASE_URL",
        "postgresql+psycopg://cris_local_migrator@127.0.0.1:55433/cris_erp_local",
    )
    assert "cris_erp_local" in env["migration_url"]()
