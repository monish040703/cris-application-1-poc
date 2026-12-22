"""Prepare Fitter allocation and timer persistence."""

from alembic import op

revision = "0005_fitter_tracking"
down_revision = "0004_production_procurement"
branch_labels = None
depends_on = None

STATEMENTS = (
    """ALTER TABLE cris_erp.work_orders
       DROP CONSTRAINT ck_work_orders_stage,
       DROP CONSTRAINT ck_work_orders_workflow_version_stage,
       DROP CONSTRAINT ck_work_orders_procurement_state,
       ADD CONSTRAINT ck_work_orders_stage CHECK (stage IN
         ('MD','Accounts','Designer','Supervisor','Operator','Fabricator','QC',
          'Production','Procurement','Fitter')),
       ADD CONSTRAINT ck_work_orders_workflow_version_stage CHECK (
         (workflow_version = 1 AND stage NOT IN ('Production','Procurement','Fitter'))
         OR (workflow_version = 2 AND stage IN
             ('Accounts','Designer','MD','Production','Procurement','Fitter'))),
       ADD CONSTRAINT ck_work_orders_procurement_state CHECK (
         (procurement_completed_at IS NULL) = (procurement_completed_by IS NULL)
         AND (stage NOT IN ('Production','Procurement','Fitter') OR production_owner_id IS NOT NULL)
         AND (procurement_completed_at IS NULL OR stage IN ('Production','Fitter'))
         AND (stage <> 'Fitter' OR procurement_completed_at IS NOT NULL))""",
    """CREATE TABLE cris_erp.fitter_allocations (
       order_id UUID PRIMARY KEY REFERENCES cris_erp.work_orders(id) ON DELETE RESTRICT,
       fitter_id UUID NOT NULL REFERENCES cris_auth.users(id) ON DELETE RESTRICT,
       allocated_by UUID NOT NULL REFERENCES cris_auth.users(id) ON DELETE RESTRICT,
       allocated_at timestamptz NOT NULL, helpers integer NOT NULL, status varchar(32) NOT NULL,
       hold_requested_at timestamptz, hold_decided_at timestamptz, completed_at timestamptz,
       UNIQUE (order_id, fitter_id),
       CONSTRAINT ck_fitter_allocations_helpers CHECK (helpers >= 0),
       CONSTRAINT ck_fitter_allocations_status CHECK (status IN (
         'Not Started','Active','Paused — Work Switched','Hold Approval Pending',
         'On Hold — Approved','Hold Rejected','Completed')))""",
    """CREATE INDEX ix_cris_erp_fitter_allocations_fitter_id
       ON cris_erp.fitter_allocations (fitter_id)""",
    """CREATE TABLE cris_erp.fitter_sessions (
       id UUID PRIMARY KEY,
       order_id UUID NOT NULL, fitter_id UUID NOT NULL,
       CONSTRAINT fk_fitter_sessions_order_id_fitter_allocations
         FOREIGN KEY (order_id, fitter_id)
         REFERENCES cris_erp.fitter_allocations(order_id, fitter_id) ON DELETE RESTRICT,
       started_at timestamptz NOT NULL, ended_at timestamptz,
       CONSTRAINT ck_fitter_sessions_chronology CHECK (ended_at >= started_at))""",
    """CREATE INDEX ix_cris_erp_fitter_sessions_order_id ON cris_erp.fitter_sessions (order_id)""",
    """CREATE UNIQUE INDEX uq_fitter_sessions_open_fitter ON cris_erp.fitter_sessions (fitter_id)
       WHERE ended_at IS NULL""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES
       ('27ade042-929a-47d2-9395-e191cd20735e','fitters.allocate','ordinary'),
       ('df271c09-275e-4426-bceb-73ae49809f0c','fitters.timer','ordinary'),
       ('dc2b1105-c2e6-4f31-a9c0-88858d967fde','fitters.hold_decide','ordinary')""",
    """INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES
       ('55402767-60db-4bd4-9c2f-cf1925fe6f7a','fitter','Fitter / Team',true,false,1)""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at)
       SELECT r.id,p.id,NULL,CURRENT_TIMESTAMP FROM cris_auth.roles r
       CROSS JOIN cris_auth.permissions p
       WHERE (r.key='fitter' AND p.code IN
          ('fitters.timer','work_orders.view','drawings.view','labour.view','labour.edit'))
       OR (r.key='production' AND p.code IN
           ('fitters.allocate','fitters.hold_decide','labour.view'))
       OR (r.key='admin' AND p.code='fitters.hold_decide')""",
)


def upgrade():
    migration = op.get_context()
    if not migration.as_sql and migration.opts.get("cris_fitter_upgrade") is not True:
        raise RuntimeError("Revision 0005 requires the dedicated guarded upgrade")
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Preserve Fitter time, allocations and Hold history before recovery")
