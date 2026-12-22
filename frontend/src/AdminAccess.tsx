import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { authClient } from "./authClient";
import type { SessionUser } from "./authClient";

const permissionLabels: Record<string, string> = {
  "work_orders.view": "View Work Orders",
  "work_orders.view_all": "View all Work Orders",
  "work_orders.create": "Create Work Orders",
  "work_orders.edit": "Edit Work Orders",
  "drawings.view": "View drawings",
  "drawings.upload": "Upload drawings",
  "operators.assign": "Assign Operators",
  "labour.view": "View labour hours",
  "labour.edit": "Record labour hours",
  "workflow.forward": "Forward",
  "workflow.reforward": "Reforward",
  "billing.view": "View Billing/DC",
  "billing.edit": "Save Billing/DC details",
  "billing.complete": "Complete invoices",
  "issues.report": "Report issues",
  "exports.download": "Export CSV / Excel",
};
const featureLabel = (code: string) =>
  permissionLabels[code] ?? "Additional approved feature";
type RoleRow = {
  id: string;
  key: string;
  name: string;
  active: boolean;
  protected: boolean;
  version: number;
};
type Code = { code: string; category: string };
export function AdminAccess({ onUpdated }: { onUpdated: () => Promise<void> }) {
  const [users, setUsers] = useState<SessionUser[]>([]);
  const [roles, setRoles] = useState<RoleRow[]>([]);
  const [codes, setCodes] = useState<Code[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState("");
  const target = users.find((u) => u.id === selected) ?? users[0];
  async function load() {
    const [u, r, p] = await Promise.all([
      authClient.request<SessionUser[]>("/users"),
      authClient.request<RoleRow[]>("/roles"),
      authClient.request<Code[]>("/permissions"),
    ]);
    setUsers(u);
    setRoles(r);
    setCodes(p);
  }
  useEffect(() => {
    let alive = true;
    Promise.all([
      authClient.request<SessionUser[]>("/users"),
      authClient.request<RoleRow[]>("/roles"),
      authClient.request<Code[]>("/permissions"),
    ])
      .then(([u, r, p]) => {
        if (alive) {
          setUsers(u);
          setRoles(r);
          setCodes(p);
        }
      })
      .catch((e: unknown) => {
        if (alive)
          setError(
            e instanceof Error
              ? e.message
              : "Unable to load access management.",
          );
      });
    return () => {
      alive = false;
    };
  }, []);
  async function run(action: () => Promise<unknown>, message: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      await load();
      await onUpdated();
      setNotice(message);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Change could not be saved.");
    } finally {
      setBusy(false);
    }
  }
  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    void run(async () => {
      await authClient.request("/users", "POST", {
        username: String(data.get("username")),
        email: String(data.get("email")).trim() || null,
        active: data.get("status") === "active",
        display_name: String(data.get("name")),
        initial_password: String(data.get("password")),
        role_ids: [String(data.get("role"))],
      });
      form.reset();
    }, "Employee created. Share the temporary password privately; first sign-in requires a change.");
  }
  return (
    <div className="erp-admin-forms" aria-busy={busy}>
      <section className="erp-panel">
        <h2>Employees & permissions</h2>
        <p>
          Only MD / Admin can change access. Changes are checked and recorded by
          the server.
        </p>
        {error && (
          <p role="alert" className="erp-form-error">
            {error}
          </p>
        )}
        {notice && (
          <p role="status" className="erp-notice">
            {notice}
          </p>
        )}
        <form
          className="erp-form"
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            const data = new FormData(form);
            void run(async () => {
              await authClient.reauthenticate(String(data.get("password")));
              form.reset();
            }, "Identity confirmed for sensitive changes.");
          }}
        >
          <label>
            Confirm your password
            <input
              type="password"
              name="password"
              required
              autoComplete="current-password"
              maxLength={128}
            />
          </label>
          <button className="erp-btn secondary" disabled={busy}>
            Confirm identity
          </button>
        </form>
      </section>
      <section className="erp-panel">
        <h2>Create an employee</h2>
        <form className="erp-form" onSubmit={create}>
          <label>
            Employee name
            <input name="name" required maxLength={100} />
          </label>
          <label>
            Login username
            <input name="username" required minLength={3} maxLength={64} autoCapitalize="none" spellCheck={false} />
          </label>
          <label>
            Recovery email (optional)
            <input
              name="email"
              type="email"
              autoComplete="off"
              maxLength={254}
            />
          </label>
          <label>
            Role
            <select name="role" required>
              {roles
                .filter((r) => r.active)
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Account status
            <select name="status">
              <option value="active">Active</option>
              <option value="disabled">Disabled</option>
            </select>
          </label>
          <label>
            Temporary password
            <input
              name="password"
              type="password"
              required
              minLength={12}
              maxLength={128}
              autoComplete="new-password"
            />
          </label>
          <button
            className="erp-btn primary"
            disabled={busy || roles.length === 0}
          >
            Create employee
          </button>
        </form>
      </section>
      {target && (
        <section className="erp-panel">
          <h2>Manage an employee</h2>
          <label className="erp-form">
            Select employee
            <select
              value={target.id}
              onChange={(e) => {
                setSelected(e.target.value);
              }}
            >
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.display_name} · {u.username ?? u.email} · {u.roles.join(", ")} · {u.active ? "Active" : "Disabled"}
                </option>
              ))}
            </select>
          </label>
          <div className="erp-form-actions">
            <button
              className="erp-btn secondary"
              disabled={busy}
              onClick={() => {
                if (
                  window.confirm(
                    `${target.active ? "Deactivate" : "Activate"} ${target.display_name}?`,
                  )
                )
                  void run(
                    () =>
                      authClient.request(`/users/${target.id}`, "PATCH", {
                        expected_version: target.version,
                        active: !target.active,
                      }),
                    "Account status saved.",
                  );
              }}
            >
              {target.active ? "Deactivate employee" : "Activate employee"}
            </button>
            <button
              className="erp-btn secondary"
              disabled={busy || !target.email}
              onClick={() =>
                void run(
                  () =>
                    authClient.request(`/users/${target.id}/recovery`, "POST"),
                  "Recovery requested. Eligible accounts receive email instructions.",
                )
              }
            >
              Send password recovery
            </button>
          </div>
          <form
            className="erp-form"
            key={`password-${target.id}`}
            onSubmit={(e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const password = String(new FormData(form).get("temporary_password"));
              form.reset();
              void run(
                () => authClient.request(`/users/${target.id}/password-reset`, "POST", {
                  expected_version: target.version,
                  temporary_password: password,
                }),
                "Temporary password set and existing sessions revoked. Share it privately.",
              );
            }}
          >
            <label>
              New temporary password
              <input name="temporary_password" type="password" autoComplete="new-password" required minLength={12} maxLength={128} />
            </label>
            <button className="erp-btn secondary" disabled={busy}>Reset employee password</button>
          </form>
          <form
            className="erp-form"
            key={target.id + "-" + target.version}
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              void run(
                () =>
                  authClient.request(`/users/${target.id}/roles`, "PUT", {
                    expected_version: target.version,
                    role_ids: data.getAll("roles").map(String),
                  }),
                "Roles saved.",
              );
            }}
          >
            <fieldset className="full">
              <legend>Employee roles</legend>
              {roles
                .filter((r) => r.active)
                .map((r) => (
                  <label key={r.id}>
                    <input
                      type="checkbox"
                      name="roles"
                      value={r.id}
                      defaultChecked={target.roles.includes(r.key)}
                    />
                    {r.name}
                  </label>
                ))}
            </fieldset>
            <button className="erp-btn primary" disabled={busy}>
              Save roles
            </button>
          </form>
          <form
            className="erp-form"
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              const value = String(data.get("allowed"));
              void run(
                () =>
                  authClient.request(
                    `/users/${target.id}/permissions/${encodeURIComponent(String(data.get("code")))}`,
                    "PUT",
                    {
                      expected_version: target.version,
                      allowed: value === "default" ? null : value === "true",
                    },
                  ),
                "Employee permission saved.",
              );
            }}
          >
            <label>
              Feature
              <select name="code">
                {codes
                  .filter((c) => c.category === "ordinary")
                  .map((c) => (
                    <option key={c.code} value={c.code}>
                      {featureLabel(c.code)}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Access
              <select name="allowed">
                <option value="default">Use role setting</option>
                <option value="true">Allow for this employee</option>
                <option value="false">Restrict for this employee</option>
              </select>
            </label>
            <button className="erp-btn primary" disabled={busy}>
              Save permission
            </button>
          </form>
          <form
            className="erp-form"
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              const code = String(data.get("code"));
              const revoke = data.get("change") === "revoke";
              void run(
                () =>
                  revoke
                    ? authClient.request(
                        `/users/${target.id}/finance-view-grants/${code}`,
                        "DELETE",
                      )
                    : authClient.request(
                        `/users/${target.id}/finance-view-grants`,
                        "POST",
                        { permission_code: code },
                      ),
                "Finance viewing permission saved.",
              );
            }}
          >
            <label>
              Finance viewing
              <select name="code">
                <option value="finance.profit.view">View profit</option>
                <option value="finance.net_profit.view">View net profit</option>
              </select>
            </label>
            <label>
              Change
              <select name="change">
                <option value="grant">Grant individual viewing</option>
                <option value="revoke">Revoke individual viewing</option>
              </select>
            </label>
            <button className="erp-btn secondary" disabled={busy}>
              Save viewing permission
            </button>
            <p className="full erp-muted">
              Viewing grants last until revoked. They do not allow editing,
              approval or delegation. No finance calculations are added.
            </p>
          </form>
        </section>
      )}
      <section className="erp-panel">
        <h2>Add a role</h2>
        <form
          className="erp-form"
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            const data = new FormData(form);
            void run(async () => {
              await authClient.request("/roles", "POST", {
                key:
                  "role_" +
                  crypto.randomUUID().replaceAll("-", "").slice(0, 12),
                name: String(data.get("name")),
              });
              form.reset();
            }, "Role created. Assign its permissions before use.");
          }}
        >
          <label>
            Role name
            <input name="name" required maxLength={100} />
          </label>

          <button className="erp-btn primary" disabled={busy}>
            Add role
          </button>
        </form>
      </section>
      <RolePermissions roles={roles} codes={codes} busy={busy} run={run} />
    </div>
  );
}
function RolePermissions({
  roles,
  codes,
  busy,
  run,
}: {
  roles: RoleRow[];
  codes: Code[];
  busy: boolean;
  run: (action: () => Promise<unknown>, message: string) => Promise<void>;
}) {
  const [selected, setSelected] = useState("");
  const [grants, setGrants] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const target =
    roles.find((r) => r.id === selected) ?? roles.find((r) => !r.protected);
  useEffect(() => {
    let active = true;
    if (!target) return;
    authClient
      .request<string[]>(`/roles/${target.id}/permissions`)
      .then((values) => {
        if (active) {
          setGrants(values);
          setLoading(false);
          setError("");
        }
      })
      .catch((e: unknown) => {
        if (active)
          setError(
            e instanceof Error ? e.message : "Unable to load role permissions.",
          );
      });
    return () => {
      active = false;
    };
  }, [target]);
  return target ? (
    <section className="erp-panel">
      <h2>Role permissions</h2>
      {error && <p role="alert">{error}</p>}
      <label className="erp-form">
        Select role
        <select
          value={target.id}
          onChange={(e) => {
            setLoading(true);
            setSelected(e.target.value);
          }}
        >
          {roles
            .filter((r) => !r.protected)
            .map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
        </select>
      </label>
      <form
        className="erp-form"
        onSubmit={(e) => {
          e.preventDefault();
          void run(
            () =>
              authClient.request(`/roles/${target.id}/permissions`, "PUT", {
                expected_version: target.version,
                codes: grants,
              }),
            "Role permissions saved.",
          );
        }}
      >
        <fieldset className="full">
          <legend>Allowed features</legend>
          {codes
            .filter((c) => c.category === "ordinary")
            .map((c) => (
              <label key={c.code}>
                <input
                  type="checkbox"
                  checked={grants.includes(c.code)}
                  onChange={(e) =>
                    setGrants((prev) =>
                      e.target.checked
                        ? [...prev, c.code]
                        : prev.filter((v) => v !== c.code),
                    )
                  }
                />
                {featureLabel(c.code)}
              </label>
            ))}
        </fieldset>
        <button className="erp-btn primary" disabled={busy || loading}>
          Save role permissions
        </button>
      </form>
    </section>
  ) : null;
}
