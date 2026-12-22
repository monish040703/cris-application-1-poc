"""Add canonical usernames and optional recovery emails without changing employee IDs."""

from alembic import op

revision = "0008_employee_usernames"
down_revision = "0007_drawing_file_decisions"
branch_labels = None
depends_on = None


def upgrade():
    migration = op.get_context()
    if not migration.as_sql and migration.opts.get("cris_employee_usernames_upgrade") is not True:
        raise RuntimeError("Revision 0008 requires a separately approved target guard")
    op.execute("ALTER TABLE cris_auth.users ADD COLUMN username varchar(64)")
    op.execute("UPDATE cris_auth.users SET username = 'legacy-' || replace(id::text, '-', '')")
    op.execute("ALTER TABLE cris_auth.users ALTER COLUMN username SET NOT NULL")
    op.execute("ALTER TABLE cris_auth.users ADD CONSTRAINT uq_users_username UNIQUE (username)")
    op.execute("""
        ALTER TABLE cris_auth.users ADD CONSTRAINT ck_users_username_normalized
        CHECK (username ~ '^[a-z0-9][a-z0-9._-]{2,63}$')
    """)
    op.execute("ALTER TABLE cris_auth.users ALTER COLUMN normalized_email DROP NOT NULL")


def downgrade():
    raise RuntimeError("Downgrade would discard usernames and cannot preserve email-free accounts")
