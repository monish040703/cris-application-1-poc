# Frozen PostgreSQL DDL retains SQL formatting.
# ruff: noqa: E501
"""Initial auth/RBAC schema only. PREPARED, NOT EXECUTED.

Requires reviewed creation/ownership of cris_auth before execution. No business
records, employee credentials or automatic migrations are included.
"""

from alembic import op

revision = "0001_auth_rbac"
down_revision = None
branch_labels = None
depends_on = None

# Frozen reviewed PostgreSQL DDL: independent of future application model changes.
STATEMENTS = (
    """CREATE TABLE cris_auth.auth_throttle_buckets (
	key BYTEA NOT NULL, 
	window_start TIMESTAMP WITH TIME ZONE NOT NULL, 
	failure_count INTEGER NOT NULL, 
	blocked_until TIMESTAMP WITH TIME ZONE, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	CONSTRAINT pk_auth_throttle_buckets PRIMARY KEY (key), 
	CONSTRAINT ck_auth_throttle_buckets_nonnegative_attempts CHECK (failure_count >= 0)
)""",
    """CREATE INDEX ix_cris_auth_auth_throttle_buckets_updated_at ON cris_auth.auth_throttle_buckets (updated_at)""",
    """CREATE TABLE cris_auth.permissions (
	id UUID NOT NULL, 
	code VARCHAR(100) NOT NULL, 
	category VARCHAR(30) NOT NULL, 
	CONSTRAINT pk_permissions PRIMARY KEY (id), 
	CONSTRAINT ck_permissions_permission_category CHECK (category IN ('ordinary','admin_management','finance_view','finance_future')), 
	CONSTRAINT uq_permissions_code UNIQUE (code)
)""",
    """CREATE UNIQUE INDEX uq_permission_id_category ON cris_auth.permissions (id, category)""",
    """CREATE TABLE cris_auth.roles (
	id UUID NOT NULL, 
	key VARCHAR(50) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	active BOOLEAN NOT NULL, 
	protected BOOLEAN NOT NULL, 
	version INTEGER NOT NULL, 
	CONSTRAINT pk_roles PRIMARY KEY (id), 
	CONSTRAINT ck_roles_role_version CHECK (version >= 1), 
	CONSTRAINT ck_roles_admin_protected CHECK (key <> 'admin' OR (protected AND active)), 
	CONSTRAINT uq_roles_key UNIQUE (key), 
	CONSTRAINT uq_roles_name UNIQUE (name)
)""",
    """CREATE TABLE cris_auth.users (
	id UUID NOT NULL, 
	normalized_email VARCHAR(254) NOT NULL, 
	display_name VARCHAR(100) NOT NULL, 
	password_hash VARCHAR(512) NOT NULL, 
	active BOOLEAN NOT NULL, 
	must_change_password BOOLEAN NOT NULL, 
	auth_version INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	CONSTRAINT pk_users PRIMARY KEY (id), 
	CONSTRAINT ck_users_email_normalized CHECK (normalized_email = lower(btrim(normalized_email))), 
	CONSTRAINT ck_users_positive_versions CHECK (auth_version >= 1 AND version >= 1), 
	CONSTRAINT uq_users_normalized_email UNIQUE (normalized_email)
)""",
    """CREATE TABLE cris_auth.audit_events (
	id UUID NOT NULL, 
	actor_id UUID, 
	action VARCHAR(80) NOT NULL, 
	outcome VARCHAR(20) NOT NULL, 
	target_type VARCHAR(40) NOT NULL, 
	target_id VARCHAR(100), 
	request_id UUID NOT NULL, 
	occurred_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	details JSONB NOT NULL, 
	CONSTRAINT pk_audit_events PRIMARY KEY (id), 
	CONSTRAINT fk_audit_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES cris_auth.users (id) ON DELETE RESTRICT
)""",
    """CREATE INDEX ix_cris_auth_audit_events_occurred_at ON cris_auth.audit_events (occurred_at)""",
    """CREATE INDEX ix_cris_auth_audit_events_target_id ON cris_auth.audit_events (target_id)""",
    """CREATE TABLE cris_auth.password_reset_tokens (
	id UUID NOT NULL, 
	user_id UUID NOT NULL, 
	token_hash BYTEA NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	used_at TIMESTAMP WITH TIME ZONE, 
	CONSTRAINT pk_password_reset_tokens PRIMARY KEY (id), 
	CONSTRAINT ck_password_reset_tokens_reset_digest_length CHECK (octet_length(token_hash) = 32), 
	CONSTRAINT ck_password_reset_tokens_reset_expiry CHECK (expires_at > created_at), 
	CONSTRAINT ck_password_reset_tokens_reset_used_time CHECK (used_at IS NULL OR used_at >= created_at), 
	CONSTRAINT uq_password_reset_tokens_token_hash UNIQUE (token_hash), 
	CONSTRAINT fk_password_reset_tokens_user_id_users FOREIGN KEY(user_id) REFERENCES cris_auth.users (id) ON DELETE RESTRICT
)""",
    """CREATE INDEX ix_cris_auth_password_reset_tokens_expires_at ON cris_auth.password_reset_tokens (expires_at)""",
    """CREATE INDEX ix_cris_auth_password_reset_tokens_user_id ON cris_auth.password_reset_tokens (user_id)""",
    """CREATE TABLE cris_auth.role_permissions (
	role_id UUID NOT NULL, 
	permission_id UUID NOT NULL, 
	assigned_by UUID, 
	assigned_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	CONSTRAINT pk_role_permissions PRIMARY KEY (role_id, permission_id), 
	CONSTRAINT fk_role_permissions_role_id_roles FOREIGN KEY(role_id) REFERENCES cris_auth.roles (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_role_permissions_permission_id_permissions FOREIGN KEY(permission_id) REFERENCES cris_auth.permissions (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_role_permissions_assigned_by_users FOREIGN KEY(assigned_by) REFERENCES cris_auth.users (id) ON DELETE RESTRICT
)""",
    """CREATE INDEX ix_cris_auth_role_permissions_permission_id ON cris_auth.role_permissions (permission_id)""",
    """CREATE TABLE cris_auth.sessions (
	id UUID NOT NULL, 
	token_hash BYTEA NOT NULL, 
	csrf_token_hash BYTEA NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	user_id UUID, 
	auth_version INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	absolute_expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reauthenticated_at TIMESTAMP WITH TIME ZONE, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	CONSTRAINT pk_sessions PRIMARY KEY (id), 
	CONSTRAINT ck_sessions_token_digest_length CHECK (octet_length(token_hash) = 32), 
	CONSTRAINT ck_sessions_csrf_digest_length CHECK (octet_length(csrf_token_hash) = 32), 
	CONSTRAINT ck_sessions_kind_identity CHECK ((kind = 'prelogin' AND user_id IS NULL AND auth_version IS NULL) OR (kind = 'authenticated' AND user_id IS NOT NULL AND auth_version >= 1)), 
	CONSTRAINT ck_sessions_session_times CHECK (last_seen_at >= created_at AND absolute_expires_at > created_at AND last_seen_at <= absolute_expires_at), 
	CONSTRAINT uq_sessions_token_hash UNIQUE (token_hash), 
	CONSTRAINT fk_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES cris_auth.users (id) ON DELETE RESTRICT
)""",
    """CREATE INDEX ix_cris_auth_sessions_absolute_expires_at ON cris_auth.sessions (absolute_expires_at)""",
    """CREATE INDEX ix_cris_auth_sessions_user_id ON cris_auth.sessions (user_id)""",
    """CREATE TABLE cris_auth.user_permission_grants (
	id UUID NOT NULL, 
	user_id UUID NOT NULL, 
	permission_id UUID NOT NULL, 
	category VARCHAR(30) NOT NULL, 
	granted_by UUID NOT NULL, 
	granted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	revoked_by UUID, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	CONSTRAINT pk_user_permission_grants PRIMARY KEY (id), 
	CONSTRAINT fk_user_permission_grants_permission_id_permissions FOREIGN KEY(permission_id, category) REFERENCES cris_auth.permissions (id, category) ON DELETE RESTRICT, 
	CONSTRAINT ck_user_permission_grants_view_only_grant CHECK (category = 'finance_view'), 
	CONSTRAINT ck_user_permission_grants_grant_revocation CHECK ((revoked_at IS NULL AND revoked_by IS NULL) OR (revoked_at >= granted_at AND revoked_by IS NOT NULL)), 
	CONSTRAINT fk_user_permission_grants_user_id_users FOREIGN KEY(user_id) REFERENCES cris_auth.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_permission_grants_granted_by_users FOREIGN KEY(granted_by) REFERENCES cris_auth.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_permission_grants_revoked_by_users FOREIGN KEY(revoked_by) REFERENCES cris_auth.users (id) ON DELETE RESTRICT
)""",
    """CREATE INDEX ix_cris_auth_user_permission_grants_user_id ON cris_auth.user_permission_grants (user_id)""",
    """CREATE UNIQUE INDEX uq_active_finance_grant ON cris_auth.user_permission_grants (user_id, permission_id) WHERE revoked_at IS NULL""",
    """CREATE TABLE cris_auth.user_roles (
	user_id UUID NOT NULL, 
	role_id UUID NOT NULL, 
	assigned_by UUID, 
	assigned_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	CONSTRAINT pk_user_roles PRIMARY KEY (user_id, role_id), 
	CONSTRAINT fk_user_roles_user_id_users FOREIGN KEY(user_id) REFERENCES cris_auth.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_roles_role_id_roles FOREIGN KEY(role_id) REFERENCES cris_auth.roles (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_roles_assigned_by_users FOREIGN KEY(assigned_by) REFERENCES cris_auth.users (id) ON DELETE RESTRICT
)""",
    """CREATE INDEX ix_cris_auth_user_roles_role_id ON cris_auth.user_roles (role_id)""",
    """INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','admin','MD / Admin',true,true,1)""",
    """INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES ('a4c5e081-347d-5d55-9802-b61dd935e4c2','accountant','Accountant',true,false,1)""",
    """INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES ('7768aa9c-04ab-5194-a6af-70e647d923be','designer','Designer',true,false,1)""",
    """INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES ('a39a4c97-7bc3-54e8-9641-5d138cc2b884','supervisor','Supervisor',true,false,1)""",
    """INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES ('3cf4a4e3-f2be-5c5d-9cc9-f2617aa02709','operator','Machine Operator',true,false,1)""",
    """INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES ('bba11734-86e5-5800-b26e-3f22a2de1080','fabricator','Fabricator / Fitter',true,false,1)""",
    """INSERT INTO cris_auth.roles (id,key,name,active,protected,version) VALUES ('3ed9ee36-db85-5498-b41f-8f8d80b82947','qc','Quality Control',true,false,1)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('7c9c87bf-473e-50fe-aa48-03d0483db629','audit.view','admin_management')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','7c9c87bf-473e-50fe-aa48-03d0483db629',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('367a40b8-1201-5144-9312-450aa9f8450d','finance.net_profit.approve','finance_future')""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('c0e4926f-00c2-5884-9b7f-ef78f6307f52','finance.net_profit.edit','finance_future')""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('b5c0343a-5722-528d-919f-14793b220ef7','finance.net_profit.view','finance_view')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','b5c0343a-5722-528d-919f-14793b220ef7',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('4cd305c2-7651-5a35-bf69-d37b44c3af6e','finance.profit.approve','finance_future')""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('027e46bc-6549-5e21-af5c-bc2734e2863b','finance.profit.edit','finance_future')""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('03ef3fda-f3dd-586c-bf4b-e7f9350a713c','finance.profit.view','finance_view')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','03ef3fda-f3dd-586c-bf4b-e7f9350a713c',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('1ff8f6bb-8ef4-5a4b-b8e6-7ea0f3fd81ee','finance_grants.edit','admin_management')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','1ff8f6bb-8ef4-5a4b-b8e6-7ea0f3fd81ee',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('6bbd0aed-3db6-5f05-97ad-09babfcd9fa8','permissions.edit','admin_management')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','6bbd0aed-3db6-5f05-97ad-09babfcd9fa8',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('f789e69b-97b1-5d6f-987d-520a6f196c63','permissions.view','admin_management')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','f789e69b-97b1-5d6f-987d-520a6f196c63',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('20a76d6e-ad6f-5655-8749-aad9e7480bf4','roles.edit','admin_management')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','20a76d6e-ad6f-5655-8749-aad9e7480bf4',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('116e3697-ae06-5db8-b84e-eb863446ecc3','roles.view','admin_management')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','116e3697-ae06-5db8-b84e-eb863446ecc3',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('b0adb332-c7c9-5fcd-8e89-4da501ab51fa','users.edit','admin_management')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','b0adb332-c7c9-5fcd-8e89-4da501ab51fa',NULL,CURRENT_TIMESTAMP)""",
    """INSERT INTO cris_auth.permissions (id,code,category) VALUES ('4ff84183-386e-5bfa-a6a8-6781ec25c0af','users.view','admin_management')""",
    """INSERT INTO cris_auth.role_permissions (role_id,permission_id,assigned_by,assigned_at) VALUES ('fb6dc0c3-d78c-523d-b072-e325ec5b4906','4ff84183-386e-5bfa-a6a8-6781ec25c0af',NULL,CURRENT_TIMESTAMP)""",
)


def upgrade():
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Auth data must be preserved; use a separately reviewed recovery plan")
