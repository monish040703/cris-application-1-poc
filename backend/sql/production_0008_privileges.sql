-- Prepared for the separately approved first production installation only.
\set ON_ERROR_STOP on
\if :{?execute_approved_grants}
\else
\echo Missing explicit execute_approved_grants parameter.
SELECT 1/0; -- ON_ERROR_STOP terminates psql without committing.
\endif
\if :execute_approved_grants
\else
SELECT 1/0; -- ON_ERROR_STOP terminates psql without committing.
\endif
\if :{?expected_oid}
\else
SELECT 1/0; -- ON_ERROR_STOP terminates psql without committing.
\endif
\if :{?expected_marker}
\else
SELECT 1/0; -- ON_ERROR_STOP terminates psql without committing.
\endif
\if :{?expected_owner}
\else
SELECT 1/0; -- ON_ERROR_STOP terminates psql without committing.
\endif
BEGIN;
SELECT current_database()='cris_erp_production'
  AND current_user='cris_erp_migrator' AND session_user=current_user
  AND inet_server_addr()='127.0.0.1'::inet AND inet_server_port()=5432
  AND current_setting('server_version_num')::int/10000=17 AND NOT pg_is_in_recovery()
  AND (SELECT count(*) FROM pg_namespace WHERE nspname IN ('cris_auth','cris_erp')
         AND pg_get_userbyid(nspowner)=current_user)=2
  AND NOT EXISTS (SELECT FROM pg_stat_activity
      WHERE datname=current_database() AND pid<>pg_backend_pid())
  AND EXISTS (SELECT 1 FROM pg_database WHERE datname=current_database()
      AND oid::text=:'expected_oid' AND pg_get_userbyid(datdba)=:'expected_owner'
      AND shobj_description(oid,'pg_database')=:'expected_marker'
      AND :'expected_marker' ~ '^cris-erp-production:[a-f0-9]{32}$') AS target_ok \gset
\if :target_ok
\else
\echo Incorrect production identity.
SELECT 1/0; -- ON_ERROR_STOP terminates psql without committing.
\endif
SELECT (SELECT array_agg(version_num) FROM cris_auth.alembic_version)
  = ARRAY['0008_employee_usernames']::varchar[] AS revision_ok \gset
\if :revision_ok
\else
\echo Expected sole revision 0008.
SELECT 1/0; -- ON_ERROR_STOP terminates psql without committing.
\endif

GRANT USAGE ON SCHEMA cris_auth, cris_erp TO cris_erp_runtime;
GRANT SELECT ON cris_auth.roles, cris_auth.permissions, cris_auth.role_permissions,
  cris_auth.user_permission_grants, cris_auth.user_permission_overrides, cris_auth.password_reset_tokens
  TO cris_erp_runtime;
GRANT UPDATE (version) ON cris_auth.roles TO cris_erp_runtime;
GRANT UPDATE (used_at) ON cris_auth.password_reset_tokens TO cris_erp_runtime;
GRANT SELECT, INSERT ON cris_auth.users, cris_auth.user_roles, cris_auth.sessions,
  cris_auth.auth_throttle_buckets, cris_auth.audit_events TO cris_erp_runtime;
GRANT UPDATE (password_hash,must_change_password,auth_version,version,updated_at)
  ON cris_auth.users TO cris_erp_runtime;
GRANT UPDATE (csrf_token_hash,last_seen_at,revoked_at) ON cris_auth.sessions
  TO cris_erp_runtime;
GRANT UPDATE (window_start,failure_count,blocked_until,updated_at) ON cris_auth.auth_throttle_buckets
  TO cris_erp_runtime;
GRANT SELECT ON cris_erp.number_counter, cris_erp.drawing_files, cris_erp.drawing_revisions,
  cris_erp.revision_files, cris_erp.labour_entries, cris_erp.issues TO cris_erp_runtime;
GRANT UPDATE (next_number) ON cris_erp.number_counter TO cris_erp_runtime;
GRANT SELECT, INSERT ON cris_erp.work_orders, cris_erp.assignments, cris_erp.transfers,
  cris_erp.mutation_receipts TO cris_erp_runtime;
GRANT UPDATE (stage,owner_id,version) ON cris_erp.work_orders TO cris_erp_runtime;
GRANT UPDATE (ended_at) ON cris_erp.assignments TO cris_erp_runtime;
GRANT UPDATE (production_owner_id, procurement_completed_by, procurement_completed_at)
  ON cris_erp.work_orders TO cris_erp_runtime;
GRANT INSERT (id, order_id, number, note, author_id, saved_at, submitted_at,
              decision, review_note, reviewed_by, reviewed_at)
  ON cris_erp.drawing_revisions TO cris_erp_runtime;
GRANT UPDATE (decision, review_note, reviewed_by, reviewed_at)
  ON cris_erp.drawing_revisions TO cris_erp_runtime;
GRANT INSERT (revision_id, file_id)
  ON cris_erp.revision_files TO cris_erp_runtime;
GRANT SELECT ON cris_erp.fitter_allocations, cris_erp.fitter_sessions
  TO cris_erp_runtime;
GRANT INSERT (order_id, fitter_id, allocated_by, allocated_at, helpers, status,
              hold_requested_at, hold_decided_at, completed_at)
  ON cris_erp.fitter_allocations TO cris_erp_runtime;
GRANT UPDATE (status, hold_requested_at, hold_decided_at, completed_at)
  ON cris_erp.fitter_allocations TO cris_erp_runtime;
GRANT INSERT (id, order_id, fitter_id, started_at, ended_at)
  ON cris_erp.fitter_sessions TO cris_erp_runtime;
GRANT UPDATE (ended_at) ON cris_erp.fitter_sessions TO cris_erp_runtime;
GRANT INSERT (id, order_id, person, normalized_person, date, hours, actor_id, at)
  ON cris_erp.labour_entries TO cris_erp_runtime;
GRANT SELECT ON cris_erp.work_order_closures TO cris_erp_runtime;
GRANT INSERT (order_id, invoice_number, dc_number, dc_date, closed_by, closed_at)
  ON cris_erp.work_order_closures TO cris_erp_runtime;
GRANT INSERT (id, order_id, description, actor_id, at)
  ON cris_erp.issues TO cris_erp_runtime;
GRANT UPDATE (billing_ready) ON cris_erp.work_orders TO cris_erp_runtime;
GRANT UPDATE (active, display_name) ON cris_auth.users TO cris_erp_runtime;
GRANT INSERT (id,order_id,uploaded_by,name,size,content_type,sha256,at)
  ON cris_erp.drawing_files TO cris_erp_runtime;
GRANT SELECT, INSERT ON cris_erp.drawing_file_decisions TO cris_erp_runtime;

-- Existing employee, custom-role and individual-permission management.
GRANT DELETE ON cris_auth.user_roles, cris_auth.role_permissions,
  cris_auth.user_permission_overrides TO cris_erp_runtime;
GRANT INSERT ON cris_auth.roles, cris_auth.role_permissions, cris_auth.user_permission_overrides,
  cris_auth.user_permission_grants, cris_auth.password_reset_tokens TO cris_erp_runtime;
GRANT UPDATE (name, active) ON cris_auth.roles TO cris_erp_runtime;
GRANT UPDATE (allowed, assigned_by, assigned_at)
  ON cris_auth.user_permission_overrides TO cris_erp_runtime;
GRANT UPDATE (revoked_at, revoked_by) ON cris_auth.user_permission_grants TO cris_erp_runtime;
GRANT UPDATE (project, project_type, po_number, dc_number, dc_date,
              quantity, unit, start_date, due_date, priority)
  ON cris_erp.work_orders TO cris_erp_runtime;

-- The dedicated backup login reads the complete protected recovery data set.
GRANT USAGE ON SCHEMA cris_auth, cris_erp TO cris_erp_backup;
GRANT SELECT ON ALL TABLES IN SCHEMA cris_auth, cris_erp TO cris_erp_backup;

DO $verify$
BEGIN
  IF NOT has_table_privilege('cris_erp_runtime','cris_auth.users','SELECT')
     OR NOT has_table_privilege('cris_erp_runtime','cris_auth.users','INSERT')
     OR NOT has_column_privilege('cris_erp_runtime','cris_auth.users','active','UPDATE')
     OR NOT has_column_privilege('cris_erp_runtime','cris_auth.users','password_hash','UPDATE')
     OR NOT has_column_privilege('cris_erp_runtime','cris_auth.sessions','revoked_at','UPDATE')
     OR NOT has_table_privilege('cris_erp_runtime','cris_auth.audit_events','INSERT')
     OR NOT has_table_privilege('cris_erp_backup','cris_erp.drawing_files','SELECT')
     OR (SELECT count(*) FROM pg_roles r
        WHERE rolname IN ('cris_erp_runtime','cris_erp_backup') AND rolcanlogin
          AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
          AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)) <> 2
     OR EXISTS (
        SELECT FROM pg_roles r WHERE rolname IN ('cris_erp_runtime','cris_erp_backup')
          AND (has_database_privilege(r.oid,current_database(),'CREATE,TEMP')
            OR EXISTS (SELECT FROM pg_namespace n WHERE has_schema_privilege(r.oid,n.oid,'CREATE'))
            OR has_any_column_privilege(r.oid,'cris_auth.audit_events','UPDATE')
            OR has_table_privilege(r.oid,'cris_auth.audit_events','DELETE,TRUNCATE')
            OR has_any_column_privilege(r.oid,'cris_erp.drawing_file_decisions','UPDATE')
            OR has_table_privilege(r.oid,'cris_erp.drawing_file_decisions','DELETE,TRUNCATE'))
     )
     OR EXISTS (
        SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
          WHERE n.nspname IN ('cris_auth','cris_erp') AND c.relkind IN ('r','p')
          AND (has_any_column_privilege('cris_erp_backup',c.oid,'INSERT,UPDATE')
               OR has_table_privilege('cris_erp_backup',c.oid,'DELETE,TRUNCATE'))
     ) THEN
    RAISE EXCEPTION 'Unexpected production runtime or backup permissions';
  END IF;
END
$verify$;
COMMIT;
