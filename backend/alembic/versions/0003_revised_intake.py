"""Distinguish revised intake from historical workflow records. Not applied."""

from alembic import op

revision = "0003_revised_intake"
down_revision = "0002_workflow"
branch_labels = None
depends_on = None

STATEMENTS = (
    "ALTER TABLE cris_erp.work_orders ADD COLUMN workflow_version INTEGER DEFAULT 1 NOT NULL",
    "ALTER TABLE cris_erp.work_orders ADD CONSTRAINT ck_work_orders_workflow_version_stage "
    "CHECK (workflow_version = 1 OR (workflow_version = 2 AND stage IN ('Accounts', 'Designer')))",
)


def upgrade():
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Preserve revised Work Orders and approve recovery before rollback")
