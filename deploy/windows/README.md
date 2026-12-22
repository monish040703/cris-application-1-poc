# CRIS ERP on a company Windows host

Target `https://erp.crisgroup.co.in`. This package assumes PostgreSQL, FastAPI and the Tunnel connector run on the same company PC. Existing Linux files remain usable. Commands below are for an approved Windows installation only.

## 1. Host acceptance

Run `powershell.exe -NoProfile -File .\deploy\windows\host-check.ps1` on the candidate machine. Return its Windows edition/build and support status, CPU cores, RAM, system and database volume free space, domain membership, listener conflicts and the intended maintenance owner. The proposed sizing floor for a small pilot is a supported, patched x64 Windows Pro/Enterprise or Server edition, 4 cores, 16 GB RAM and an SSD with 100 GB free after Windows and application installation. Size the database, CAD and backups separately from measured upload size, retention, peak users and restore time. Require wired LAN, stable power/UPS, recovery after power loss and a tested maintenance schedule. Disable sleep on AC for the selected host. Reject a shared PC subject to shutdowns, an unsupported OS, port conflicts, or insufficient storage until resolved. The floor is a project estimate rather than benchmark evidence.

## 2. Release and Windows services

1. Obtain company approval for the PC and installation. Install the approved x64 Python 3.13 patch, PostgreSQL 17 patch, a supported Node release meeting `frontend/package.json`, and reviewed WinSW and cloudflared binaries. Verify installer provenance and hashes. Use an approved source bundle or an already verified real frontend build.
2. Place code under `C:\CRIS\ERP`. From there:
   ```powershell
   py -3.13 -m venv .\venv
   .\venv\Scripts\python.exe -m pip install -r .\backend\requirements.lock
   Set-Location .\frontend
   npm ci
   $env:VITE_APP_MODE = 'real'
   npm run build
   Get-Content .\dist\cris-build-mode.txt
   ```
   The marker must read `real`. FastAPI serves the compiled files and API on the same origin. Do not run Vite in production.
3. Stage secrets in `C:\ProgramData\CRIS\secrets`. Copy `runtime.json.example` to private `runtime.json` and populate it through the company secret process. Put only the single PostgreSQL runtime entry in `runtime.pgpass`. Keep backup and migration passfiles separate. Restrict ACL inheritance and grant only Administrators, SYSTEM and the specific service account that needs each file. Back up secrets separately in the company vault. Treat the HMAC key, passfiles and Tunnel JSON as credentials.
4. Use a dedicated least-privileged Windows ERP identity with **Log on as a service**, interactive login disabled, read/execute rights to code and build, and write access to its protected log directory. Configure separate PostgreSQL and backup identities. Never run the ERP as LocalSystem or an administrator. Use Services or approved managed-service-account tooling to assign credentials with no secrets on the command line.
5. Create and verify `CrisPostgres` first. Copy the approved WinSW executable as `CrisErp.exe` alongside `CrisErp.xml`. From `C:\CRIS\ERP\deploy\windows`, install using `& .\CrisErp.exe install`, set its Log On identity in Services **before starting**, then `Start-Service CrisErp`. Confirm its Automatic start, PostgreSQL dependency and recovery. Forward no ports from the router. [WinSW XML configuration](https://github.com/winsw/winsw/blob/v3/docs/xml-config-file.md)
6. From the PC, run `curl.exe -f -H "Host: erp.crisgroup.co.in" http://127.0.0.1:8000/api/v1/health/live` and repeat for `/ready`. Readiness checks PostgreSQL connectivity. CAD readiness is a separate acceptance check. From another LAN PC verify ports 5432 and 8000 are unreachable. Keep firewall profiles enabled, default inbound block, and remove any installer-added wide inbound rule for PostgreSQL. SMB uses approved outbound LAN access to the NAS only. Never expose PostgreSQL, RDP or SMB publicly.
7. Verify operation after a reboot **before any user logs in**. Check service accounts, logs, recovery, database readiness and browser sign-in through Access. Schedule Windows patches and confirm restart recovery. Retrieve protected WinSW logs and Windows Event Viewer entries if a service fails.

## 3. Dedicated PostgreSQL production database

Install a new dedicated cluster under a protected local NTFS directory with `CrisPostgres` Automatic. Use the installer or the documented `pg_ctl register -D <approved-data-directory> -N CrisPostgres -S auto` workflow and assign the approved service account before starting. Set `listen_addresses='127.0.0.1'`, port 5432 and `password_encryption='scram-sha-256'`. Use exact database/role loopback SCRAM HBA rules with no broad allow or trust. Verify effective rule order and other-database CONNECT. If 5432 is occupied, stop and get a reviewed target change. [PostgreSQL 17 Windows service registration](https://www.postgresql.org/docs/17/app-pg-ctl.html)

Have the DBA create `cris_erp_production` with a separate NOLOGIN owner, `cris_erp_migrator`, `cris_erp_runtime`, and read-only `cris_erp_backup`. Set NOINHERIT and no elevated role attributes or memberships. Set passwords privately with the DBA client. Revoke PUBLIC CONNECT, TEMP and public-schema CREATE on the dedicated target. Set a reviewed database comment as its identity marker. Give the migrator ownership of ERP schemas and runtime USAGE and explicit per-table/column grants after migration. Backup receives only the reads required for the complete logical dump and schema/version verification. Keep audit and file decisions append-only. No role should reach unrelated databases. Never target `cris_application_1`, `cris_erp_dev`, or the rehearsal database.

### Guarded initial migration

Keep ERP, backup tasks and other clients stopped. Precreate empty `cris_auth` and `cris_erp`, owned by `cris_erp_migrator`. Use a DBA-generated, unique database comment in the form `cris-erp-production:<32 lowercase hex digits>`. Record the actual owner, marker and OID from the approved host. From `backend`, set the following in a private migration operator shell:

```powershell
$env:MIGRATION_DATABASE_URL = 'postgresql+psycopg://cris_erp_migrator@127.0.0.1:5432/cris_erp_production'
$env:PGPASSFILE = 'C:\ProgramData\CRIS\secrets\migrator.pgpass'
$env:CRIS_PRODUCTION_APPROVAL_FILE = 'C:\ProgramData\CRIS\secrets\migration-approval.json'
..\venv\Scripts\python.exe -m alembic upgrade 0008_employee_usernames --sql
..\venv\Scripts\python.exe -m app.production_migration
```

The SQL preview is offline. Preflight connects read-only and checks the exact IPv4 endpoint, owner, OID, marker, login/session user, PostgreSQL major version, empty owned schemas and absence of other sessions. Take a custom-format dump of the identified database and record its SHA-256 and capture time. Verify the archive and rehearse restoration on a separately approved isolated target. Create the private JSON from `migration-approval.json.example`. Restrict writes to the DBA/change approver and read access to the migration operator and administrators. Keep the guarded dump and approved PostgreSQL binaries protected from changes. Set both approval fields only after signed authorization and verified recovery.

Before setting approval, use PostgreSQL 17 `pg_dump.exe -w -h 127.0.0.1 -p 5432 -U cris_erp_migrator -d cris_erp_production --format=custom --file=<new-private-archive>` in the same private shell. Check its exit code, run `pg_restore.exe --list <archive>` and confirm the database name. Record the archive path and `Get-FileHash -Algorithm SHA256 -LiteralPath <archive>` result in the approval file. The guard also fully decodes the archive offline before connecting.

After that separate approval, in the same shell:

```powershell
$env:CRIS_PRODUCTION_BOOTSTRAP = '1'
..\venv\Scripts\python.exe -m alembic upgrade 0008_employee_usernames
Remove-Item Env:CRIS_PRODUCTION_BOOTSTRAP
```

The guard checks the archive hash, archive database name and offline decode, then checks live identity and empty schema state inside the upgrade transaction. A failure requires examination before retry. This path supports first bootstrap only. Verify sole revision 0008, ownership, and reviewed least-privilege runtime and backup ACLs before starting ERP.

### Employee login release gate

The username build requires Alembic revision 0008. It adds unique canonical usernames, backfills existing accounts as `legacy-<UUID without hyphens>`, and allows a null recovery email. The original normalized email remains a sign-in alias for backfilled accounts. New accounts use their assigned username. The one-way migration deliberately refuses downgrade because email-free employees and assigned usernames cannot be represented by revision 0007. Keep a verified pre-upgrade backup. If recovery is needed after a failed release, restore an approved backup into a separate target and reconcile later writes before cutover.

The isolated 0008 username rehearsal passed. On the company host, start with a new empty database and never import rehearsal data. Keep ERP, Tunnel and scheduled backup stopped until revision, schema ownership and grants have been verified. The production approval JSON must explicitly name `0008_employee_usernames` in `target_revision`.

After separate approval for the grants, have the DBA configure the exact database CONNECT privileges for runtime and backup. Execute the checked script as the existing migrator from `backend` after verifying the OID, marker and owner against the private approval file:

```powershell
$Pg = 'C:\Program Files\PostgreSQL\17\bin'
$Approval = Get-Content -Raw -LiteralPath $env:CRIS_PRODUCTION_APPROVAL_FILE | ConvertFrom-Json
$ApprovedOid = $Approval.oid
$ApprovedMarker = $Approval.marker
$ApprovedOwner = $Approval.owner
& "$Pg\psql.exe" -X -w -h 127.0.0.1 -p 5432 -U cris_erp_migrator -d cris_erp_production `
  -v execute_approved_grants=on -v "expected_oid=$ApprovedOid" `
  -v "expected_marker=$ApprovedMarker" -v "expected_owner=$ApprovedOwner" `
  -f .\sql\production_0008_privileges.sql
if ($LASTEXITCODE -ne 0) { throw 'Production ACL verification failed.' }
```

The script grants the runtime existing ERP reads and explicitly scoped business updates. Employees are inserted with canonical usernames and optional recovery email. Employee and role management can change the required profile, membership and permission fields. Audit events and drawing decisions are append-only for runtime. The backup identity receives SELECT on the protected recovery data. Verify each identity against the intended connection rules. Verify that unrelated database connections, schema creation and audit mutation are denied before releasing the service.

### First production Admin

Use this one-time operation only after a separate owner-approved change ticket, verified revision 0008 and a reviewed pre-bootstrap recovery point. Keep ERP and the Tunnel stopped. The DBA should provision a temporary SCRAM login named `cris_erp_provisioner` without elevated role attributes, role memberships, schema ownership, CREATE or TEMP privileges. Limit HBA access to that login, IPv4 loopback and `cris_erp_production`. Allow CONNECT there, USAGE on `cris_auth`, SELECT on `roles`, SELECT on `user_roles.user_id` and `user_roles.role_id`, SELECT on `alembic_version.version_num`, and INSERT on `users`, `user_roles` and `audit_events` in `cris_auth`. Review effective grants and deny access from that role to other databases and application schemas. Keep its separate passfile private.

In the private approval JSON used by the guarded migration, record `provisioner`, `first_admin_ticket` and `first_admin_approved`. Set approval to true only after the owner authorizes the operation. Reuse the verified database OID, owner and marker. In a private interactive PowerShell session from `backend`:

```powershell
$env:CRIS_PRODUCTION_APPROVAL_FILE = 'C:\ProgramData\CRIS\secrets\migration-approval.json'
$env:PGPASSFILE = 'C:\ProgramData\CRIS\secrets\provisioner.pgpass'
$env:BOOTSTRAP_DATABASE_URL = 'postgresql+psycopg://cris_erp_provisioner@127.0.0.1:5432/cris_erp_production'
..\venv\Scripts\python.exe -m app.provision --production --execute-approved-bootstrap
Remove-Item Env:BOOTSTRAP_DATABASE_URL, Env:PGPASSFILE, Env:CRIS_PRODUCTION_APPROVAL_FILE
```

The CLI validates both PostgreSQL identities, the endpoint, owner, OID, marker, revision and role restrictions before prompting. Enter the approved Admin username, optional recovery email, display name and a new strong passphrase at the hidden prompt. The operation is transactional, rejects an existing Admin membership and records `admin.bootstrapped` without credentials. Confirm a single authorized membership, password-change requirement and the audit event. Immediately disable the temporary login, revoke its grants and remove its HBA entry and passfile through the approved DBA change. Verify first sign-in and password change through employee-only Access with MFA before authorizing any further onboarding. If execution is uncertain, inspect the Admin membership and audit event before any retry.

## 4. NAS checklist

Precreate a dedicated directory such as `\\approved-nas\cris-cad\CRIS-ERP`. Use a dedicated domain or managed service identity recognized by the NAS, with SMB signing/encryption according to company policy. Grant that identity share access and directory traverse, list/read attributes, read files and create/write new files. Avoid Full Control, permission changes and deletion rights. Verify effective permissions and NTFS/NAS inheritance, including whether the NAS can restrict post-create writes outside the application. Give backup its own read-only principal. Keep restore and maintenance access with authorized administrators. Keep mapped drives and interactive credentials out of the service. [Microsoft UNC service guidance](https://learn.microsoft.com/en-us/windows/desktop/services/services-and-redirected-drives)

CAD starts disabled. After separate NAS approval, set `PRIVATE_CAD_ENABLED` to `"true"`, `CAD_STORAGE_BACKEND` to `"windows-smb"`, and `WINDOWS_SMB_ROOT` to the precreated UNC directory in the private runtime JSON. Escape each backslash in JSON. The adapter opens a UUID-named file exclusively, rejects reparse points and linked files, and verifies size and SHA-256 on the handle used to serve the file. The database continues to control which revisions can be served. A failed upload before metadata commit can leave an unreferenced private file. Reconcile such files with the DBA and NAS owner before any separately approved cleanup. [Windows CreateFileW semantics](https://learn.microsoft.com/en-us/windows/desktop/api/fileapi/nf-fileapi-createfilew)

On the real host, run as the service identity and check concurrent reads, exclusive-create collisions, reparse/hard-link rejection, an interrupted upload, tampering, and both 80-file workflow branches. Disconnect and reconnect the share during an approved test. CAD requests must fail explicitly while it is unavailable and recover using the same share after reconnection. The ERP database readiness endpoint does not probe CAD. Treat an SMB outage as a separate alert and hold CAD-dependent work until storage checks pass.

## 5. Cloudflare and GoDaddy checklist

Inventory/export current DNS, including website records, MX, SPF, DKIM, DMARC, verification TXT, and DNSSEC status. Confirm the Cloudflare zone is active and independently compare website and mail before approving any registrar changes. If nameserver delegation is needed, plan a separate change with full record parity and DNSSEC handling. Only publish ERP after Access is tested. No DNS changes were made in this preparation.

Create a self-hosted Access app for the entire `erp.crisgroup.co.in` hostname. Allow the approved employee group through the company IdP with MFA. Check Free-plan seat eligibility and avoid Everyone or Bypass policies. App login and RBAC still apply behind Access. Use the supplied config with the exact team and audience and an approved locally managed Tunnel. Validate ingress with `cloudflared.exe tunnel --config C:\ProgramData\CRIS\tunnel\config.yml ingress validate`. Install `cloudflared.exe service install` and set its reviewed Windows service ImagePath to the executable followed by `--config=C:\ProgramData\CRIS\tunnel\config.yml tunnel run`. Keep connector credentials readable only by its service principal and authorized administrators. Set Automatic startup and recovery. Verify trusted HTTPS, denied/revoked employee access, no alternate origin route and that website/mail still work. [Cloudflare Windows service](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/as-a-service/windows/) · [Cloudflare Access validation](https://developers.cloudflare.com/reference-architecture/design-guides/identity-gated-edge/)

Employees without a mailbox still need an individual Cloudflare Access identity. Use a company-managed SAML or OIDC identity provider with MFA and an employee-group policy. Ask the provider to supply the stable identity claim required by the selected Access integration, using a directory identity with an email-shaped identifier if the provider requires it. This does not require a working mailbox when the provider authenticates via a password or passkey and MFA instead of email PIN. Keep ERP credentials and Admin-assigned RBAC separate. Test an employee without a mailbox end to end, including revocation, before rollout. If the company cannot supply and verify individual identities for these employees, external Access remains a release blocker. [Cloudflare identity integration](https://developers.cloudflare.com/reference-architecture/architectures/security/) · [Access policies](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/)

## 6. Automated backup and recovery

Create a scheduled Windows maintenance task for `backup-maintenance.ps1`, set to run whether the owner is logged on, disallow overlapping instances, and use a restricted identity with ERP stop/start rights, read access to CAD and its own backup passfile, and write access only to the protected backup destination. Run during an approved window with other CAD/DB writers quiesced. Provide the approved UNC `-Cad`, off-host protected `-Backups`, PG17 `-PostgresBin`, exact `-DatabaseOwner` and `-Marker`. For example:
```powershell
powershell.exe -NoProfile -File C:\CRIS\ERP\deploy\windows\backup-maintenance.ps1 `
  -Cad '\\APPROVED-NAS\cris-cad\CRIS-ERP' -Backups '\\APPROVED-BACKUP\cris' `
  -PostgresBin 'C:\Program Files\PostgreSQL\17\bin' `
  -DatabaseOwner 'APPROVED_OWNER' -Marker 'APPROVED_MARKER'
```
The script stops the ERP if running, verifies stopped status, then restarts it even if backup fails. The helper validates database identity and sole revision, rejects other database sessions, creates a custom PostgreSQL dump and CAD archive, and writes SHA-256 completion metadata. Alert on any task failure or stale completion marker. Do not use partial pairs. Pick cadence, retention, off-host immutable copies, encryption and recovery objectives with the owner. No deletion is automated.

Before accepting a backup as a recovery point, keep all application, database and CAD writers stopped from the start of capture until the database dump, CAD archive and a manifest from `cris_erp.drawing_files` are captured. The manifest must contain every file ID, byte count and SHA-256, including pending, held and rejected drawings. Keep the three artifacts under the same backup identifier. Use the manifest to compare every referenced file against the archived bytes. Verify the dump and archive checksums and decode the database archive offline. Publish the pair as recoverable only after all references match. The helper verifies each referenced file against the CAD manifest and writes `complete.json` only after verification. The marker includes hashes of the dump, CAD archive and manifest. Alert on missing files, mismatches or interrupted capture and retain the previous validated pair. After the capture window, restart the application and check readiness even if validation fails.

For restore, verify both hashes against `complete.json`. Restore into a separately approved **empty isolated restore database and empty CAD path**, with no access to live systems. Use `pg_restore --exit-on-error --single-transaction --no-owner --no-acl --dbname <approved-restore-db> <postgres.dump>`, with an explicit host, port and restore identity. Rebuild reviewed ownership and ACLs separately. Extract `cad.tar.gz` with a validated safe extractor such as Python's tarfile data filter. Check 0008 and row counts, compare every CAD file SHA-256 with the restored database, and verify restricted identities, previous login compatibility, email-free employee creation, and both closure paths. For a failed initial migration, confirm that the transaction rolled back and the target still has empty application schemas. For failure after commit or after going live, stop writes and preserve the failed instance and artifacts. Restore the last validated pair to approved replacement targets, reconcile writes after the backup, and verify version and service compatibility before an approved cutover. Revision 0008 cannot safely downgrade in place. Record duration and owner sign-off. Verify health after service restart. Keep the old build and paired backups. Disable Access and stop ERP if validation fails. Restore into approved replacement targets rather than overwriting existing company data. [PostgreSQL 17 pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html)

No company host, database, NAS or DNS has been changed. Production release requires a verified Windows host, separate approved PostgreSQL setup and guard, Windows CAD adapter validation, paired restore and reboot evidence, trusted HTTPS/Access, and explicit production approval.
