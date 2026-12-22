# CRIS ERP company-host preparation

Target hostname `erp.crisgroup.co.in`. The templates assume a dedicated Linux host with systemd and PostgreSQL on that host. Confirm its owner, disk, OS, backup capacity, trusted network and service identities before installation. Use a separate review if the company supplies another platform.

Build from `frontend` with `npm ci` and `VITE_APP_MODE=real npm run build`. Install the reviewed release and venv under `/opt/cris-erp`. Deploy `runtime.env.example` as a host-only mode-0600 file with a strong private throttle key. Store the runtime connection secret in its separate service-readable mode-0600 passfile. The production entry point serves the real build and FastAPI on one origin. The unit binds to loopback and keeps the source and build read-only. Keep private CAD disabled until the approved durable storage adapter and backup are verified.

## Database

Proposed database `cris_erp_production`, local TCP port 5432, separate administrator-owned database, migrator `cris_erp_migrator` and runtime `cris_erp_runtime`. Use SCRAM and only database-specific loopback HBA entries. Neither identity should have superuser, CREATEDB, CREATEROLE, replication, RLS bypass or memberships. Revoke PUBLIC connect/temp on this database and PUBLIC create in application schemas. Schema and table ownership belongs to the migrator. Runtime only receives CONNECT, schema USAGE and reviewed explicit table/column grants. Use the separately approved [production revision 0008 grant script](../backend/sql/production_0008_privileges.sql). Never grant audit or file-decision UPDATE, DELETE or TRUNCATE. Review cross-database PUBLIC CONNECT on the dedicated cluster.

Start with a new, empty `cris_erp_production` database and empty application schemas. The production bootstrap uses the identity-checked Alembic path in the [Windows runbook](windows/README.md) after separate authorization. Review revisions 0001–0008 offline first. Rehearsal and recovery dumps, Work Orders, accounts, audit rows and CAD files are excluded from production initialization.

## Edge access

Before publishing the Tunnel route, create a Cloudflare Access self-hosted application covering the entire hostname. Allow only the approved employee group through company identity with MFA. Use no Everyone or Bypass rule. Fill the team name and audience from that application in the Tunnel template. Verify unauthorized and revoked employee access, and verify the origin is unreachable from other machines. App login and RBAC remain required after Access. Confirm Free-plan seat eligibility with the company account. Review existing DNS records and mail before any GoDaddy change. The company machine runs the application and the Tunnel connector.

- [Cloudflare Tunnel locally managed configuration](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/configuration-file/)
- [Cloudflare identity-gated edge and Access token validation](https://developers.cloudflare.com/reference-architecture/design-guides/identity-gated-edge/)

## Verification and recovery

Check loopback liveness and PostgreSQL readiness with `curl -H 'Host: erp.crisgroup.co.in' http://127.0.0.1:8000/api/v1/health/live` and the corresponding `/ready` endpoint. Check employee HTTPS from a client through Access. Confirm session security, role denials, upload limits, authorized CAD integrity, the 80-file release case and both complete workflow routes.

Before opening employee access, quiesce writes for a paired PostgreSQL `pg_dump --format=custom` and durable CAD snapshot. Record checksums and restore both into an explicitly approved isolated restore target. Compare schema revision, selected database row counts, and CAD digests. Verify restart and recovery from retained files and secrets. Test Access disablement and service stop as containment. Roll back a failed schema/data release by restoring the paired backup to an approved target with original records preserved. Do not manually stamp Alembic or drop the production data in place.

DNS changes, production provisioning and migrations, storage access, account creation and deployment each remain subject to the consolidated production authorization.

Revision `0007_drawing_file_decisions` and the 80-file browser rehearsal passed on the isolated concurrency database. Production still requires its own approved target and migration guard, the scoped decision-table grants and repeat verification on approved infrastructure.

For a company Windows host, use the separate [Windows deployment package](windows/README.md).
