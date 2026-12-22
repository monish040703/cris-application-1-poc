"""Prepare revised drawing review and Procurement stages. Not applied."""

from alembic import op

revision = "0004_production_procurement"
down_revision = "0003_revised_intake"
branch_labels = None
depends_on = None

STATEMENTS = (
    "ALTER TABLE cris_erp.work_orders ADD COLUMN production_owner_id UUID,"
    " ADD COLUMN procurement_completed_by UUID, ADD COLUMN procurement_completed_at timestamptz",
    "ALTER TABLE cris_erp.work_orders ADD CONSTRAINT fk_work_orders_production_owner_id_users "
    "FOREIGN KEY (production_owner_id) REFERENCES cris_auth.users(id) ON DELETE RESTRICT,"
    " ADD CONSTRAINT fk_work_orders_procurement_completed_by_users "
    "FOREIGN KEY (procurement_completed_by) REFERENCES cris_auth.users(id) ON DELETE RESTRICT",
    "ALTER TABLE cris_erp.work_orders DROP CONSTRAINT ck_work_orders_stage,"
    " DROP CONSTRAINT ck_work_orders_workflow_version_stage,"
    " ADD CONSTRAINT ck_work_orders_stage CHECK "
    "(stage IN ('MD','Accounts','Designer','Supervisor','Operator','Fabricator','QC',"
    "'Production','Procurement')),"
    " ADD CONSTRAINT ck_work_orders_workflow_version_stage CHECK "
    "((workflow_version = 1 AND stage NOT IN ('Production','Procurement')) OR "
    "(workflow_version = 2 AND stage IN ('Accounts','Designer','MD','Production','Procurement'))),"
    " ADD CONSTRAINT ck_work_orders_procurement_state CHECK "
    "((procurement_completed_at IS NULL) = (procurement_completed_by IS NULL)"
    " AND (stage NOT IN ('Production','Procurement') OR production_owner_id IS NOT NULL)"
    " AND (procurement_completed_at IS NULL OR stage = 'Production'))",
    "INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES "
    "('db199120-1bc9-4c34-82ee-e6bf2285e5bc','production','Production Department',true,false,1),"
    "('5ff7cb90-5325-4484-a58e-8af16343ed0e','procurement','Material Procurement',true,false,1)",
    "INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) "
    "SELECT r.id,p.id,NULL,CURRENT_TIMESTAMP FROM cris_auth.roles r "
    "CROSS JOIN cris_auth.permissions p "
    "WHERE r.key IN ('production','procurement') "
    "AND p.code IN ('work_orders.view','workflow.forward','drawings.view')",
)


def upgrade():
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Preserve manufacturing records and approve recovery before rollback")
