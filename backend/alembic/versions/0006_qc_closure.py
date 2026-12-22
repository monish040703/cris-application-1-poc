"""Prepare optional QC and final Accountant closure."""

from alembic import op

revision = "0006_qc_closure"
down_revision = "0005_fitter_tracking"
branch_labels = None
depends_on = None

STATEMENTS = (
    """ALTER TABLE cris_erp.work_orders
       DROP CONSTRAINT ck_work_orders_stage,
       DROP CONSTRAINT ck_work_orders_workflow_version_stage,
       DROP CONSTRAINT ck_work_orders_procurement_state,
       ADD CONSTRAINT ck_work_orders_stage CHECK (stage IN
         ('MD','Accounts','Designer','Supervisor','Operator','Fabricator','QC',
          'Production','Procurement','Fitter','CLOSED')),
       ADD CONSTRAINT ck_work_orders_workflow_version_stage CHECK (
         (workflow_version = 1 AND stage NOT IN ('Production','Procurement','Fitter','CLOSED'))
         OR (workflow_version = 2 AND stage IN
             ('Accounts','Designer','MD','Production','Procurement','Fitter','QC','CLOSED'))),
       ADD CONSTRAINT ck_work_orders_procurement_state CHECK (
         (procurement_completed_at IS NULL) = (procurement_completed_by IS NULL)
         AND (stage NOT IN ('Production','Procurement','Fitter','CLOSED')
              OR production_owner_id IS NOT NULL)
         AND (procurement_completed_at IS NULL OR stage IN
              ('Production','Fitter','QC','Accounts','CLOSED'))
         AND (stage NOT IN ('Fitter','CLOSED') OR procurement_completed_at IS NOT NULL)
         AND (workflow_version <> 2 OR stage <> 'QC'
              OR (production_owner_id IS NOT NULL AND procurement_completed_at IS NOT NULL)))""",
    """CREATE TABLE cris_erp.work_order_closures (
       order_id UUID NOT NULL,
       invoice_number varchar(100) NOT NULL,
       dc_number varchar(100) NOT NULL,
       dc_date date,
       closed_by UUID NOT NULL,
       closed_at timestamptz NOT NULL,
       CONSTRAINT pk_work_order_closures PRIMARY KEY (order_id),
       CONSTRAINT fk_work_order_closures_order_id_work_orders
           FOREIGN KEY (order_id) REFERENCES cris_erp.work_orders(id) ON DELETE RESTRICT,
       CONSTRAINT fk_work_order_closures_closed_by_users
           FOREIGN KEY (closed_by) REFERENCES cris_auth.users(id) ON DELETE RESTRICT,
       CONSTRAINT ck_work_order_closures_identifier
           CHECK (btrim(invoice_number) <> '' OR btrim(dc_number) <> ''),
       CONSTRAINT ck_work_order_closures_dc_date
           CHECK (dc_date IS NULL OR btrim(dc_number) <> ''))""",
)


def upgrade():
    migration = op.get_context()
    if not migration.as_sql and migration.opts.get("cris_closure_upgrade") is not True:
        raise RuntimeError("Revision 0006 requires a separately approved upgrade guard")
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Preserve QC and closure history before recovery")
