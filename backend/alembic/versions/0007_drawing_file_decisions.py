"""Add append-only individual drawing decisions."""

from alembic import op

revision = "0007_drawing_file_decisions"
down_revision = "0006_qc_closure"
branch_labels = None
depends_on = None

SQL = """CREATE TABLE cris_erp.drawing_file_decisions (
    revision_id uuid NOT NULL, file_id uuid NOT NULL, order_version integer NOT NULL,
    decision varchar(12) NOT NULL, actor_id uuid NOT NULL, at timestamptz NOT NULL,
    PRIMARY KEY (revision_id, file_id, order_version),
    FOREIGN KEY (revision_id, file_id) REFERENCES cris_erp.revision_files(revision_id, file_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (actor_id) REFERENCES cris_auth.users(id) ON DELETE RESTRICT,
    CHECK (decision IN ('Approved','Rejected','On Hold'))
)"""


def upgrade():
    migration = op.get_context()
    if not migration.as_sql and migration.opts.get("cris_drawing_files_upgrade") is not True:
        raise RuntimeError("Revision 0007 requires a separately approved target guard")
    op.execute(SQL)


def downgrade():
    raise RuntimeError("Preserve individual drawing decisions before recovery")
