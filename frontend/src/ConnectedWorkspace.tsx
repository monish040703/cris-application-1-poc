import { EditWorkOrder } from "./EditWorkOrder";
import { useCallback, useEffect, useRef, useState } from "react";
import type { SessionUser } from "./authClient";
import { ApiError, authClient } from "./authClient";
import ErpApp from "./erp/App";
import type { Action, State, WorkOrder } from "./erp/model";
import { AdminAccess } from "./AdminAccess";
import { connectedMutation, connectedWorkspaceOrder, isConnectedOrderEditable, type ServerOrder } from "./connectedWorkflow";

type Workspace = State & { actorId: string };
type ServerWorkspace = Omit<Workspace, "orders"> & { orders: ServerOrder[] };
export interface ConnectedMode {
  edit: (order: WorkOrder) => void;
  state: State;
  actorId: string;
  busy: boolean;
  adminPanel: React.ReactNode;
  action: (action: Action) => void;
  refresh: () => void;
  signOut: () => void;
  export: (format: "csv" | "xlsx", orders: State["orders"]) => void;
}
export function ConnectedWorkspace({
  user,
  onExpired,
  onSignedOut,
}: {
  user: SessionUser;
  onExpired: () => void;
  onSignedOut: (message?: string) => void;
}) {
  const [editing, setEditing] = useState<WorkOrder | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [error, setError] = useState("");
  const [workspaceError, setWorkspaceError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const sequence = useRef(0);
  const load = useCallback(
    (signal?: AbortSignal): Promise<void> => {
      const ticket = ++sequence.current;
      return authClient
        .request<ServerWorkspace>("/workspace", "GET", undefined, signal)
        .then(async (next) => {
          if (
            !next.employees?.some(
              (p) => p.id === user.id && p.active !== false,
            ) ||
            next.actorId !== user.id ||
            !next.persistent
          )
            throw new Error("Invalid employee workspace response.");
          const actor = next.employees.find((person) => person.id === user.id);
          const queue = actor?.role === "Fitter" ? "/fitter/work-orders" :
            actor?.role === "Production" || actor?.role === "MD" ? "/production/fitter-work-orders" : null;
          const tracking = queue
            ? await authClient.request<ServerOrder[]>(queue, "GET", undefined, signal)
            : [];
          if (ticket !== sequence.current || signal?.aborted) return;
          const byId = new Map(tracking.map((order) => [order.recordId, order]));
          setWorkspace({
            ...next,
            orders: next.orders.map((order) => connectedWorkspaceOrder(order, byId.get(order.recordId))),
          });
          setWorkspaceError("");
        })
        .catch((e: unknown) => {
          if (ticket !== sequence.current || signal?.aborted) return;
          if (e instanceof DOMException && e.name === "AbortError") return;
          if (e instanceof ApiError && e.status === 401) {
            onExpired();
            return;
          }
          setWorkspaceError(e instanceof Error ? e.message : "Unable to load work.");
          if (e instanceof ApiError && e.status === 403) setWorkspace(null);
        });
    },
    [user.id, onExpired],
  );
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    const timer = window.setInterval(() => {
      if (!busyRef.current && document.visibilityState === "visible")
        void load(controller.signal);
    }, 30000);
    return () => {
      sequence.current += 1;
      controller.abort();
      window.clearInterval(timer);
    };
  }, [load]);
  async function action(value: Action) {
    if (busyRef.current || !workspace) return;
    if (value.type === "clear") {
      setWorkspace({ ...workspace, notice: "", error: false });
      setError("");
      setWorkspaceError("");
      return;
    }
    if (value.type === "reset") return;
    busyRef.current = true;
    setBusy(true);
    setError("");
    try {
      if (value.type === "create") {
        await authClient.request("/work-orders", "POST", {
          ...value.order,
          request_id: value.requestId ?? crypto.randomUUID(),
        });
      } else if ("id" in value) {
        const order = workspace.orders.find((o) => o.id === value.id);
        if (!order?.recordId || !order.version)
          throw new Error("Reload this Work Order before saving.");
        const files: string[] = [];
        if (value.type === "drawing") {
          for (const file of value.files) {
            files.push(file.file ? (await authClient.upload(order.recordId, file.file)).id : file.id);
          }
        }
        const command = connectedMutation(order, value,
          ("requestId" in value ? value.requestId : undefined) ?? crypto.randomUUID(), files);
        await authClient.request(command.path, command.method ?? "POST", command.body);
      } else throw new Error("Use Employees & permissions for access changes.");
      await load();
      setWorkspace((prev) =>
        prev ? { ...prev, notice: "Saved to the server.", error: false } : prev,
      );
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        onExpired();
        return;
      }
      setError(e instanceof Error ? e.message : "The change was not saved.");
      if (e instanceof ApiError && (e.status === 409 || e.status === 403))
        await load();
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }
  async function signOut() {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError("");
    try {
      await authClient.logout();
      onSignedOut("Signed out.");
    } catch {
      setError("Server sign-out could not be confirmed. Select Sign out to retry.");
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }
  async function exportReport(format: "csv" | "xlsx", orders: State["orders"]) {
    try {
      const query = new URLSearchParams();
      for (const order of orders)
        if (order.recordId) query.append("order_ids", order.recordId);
      const blob = await authClient.download(
        `/api/v1/reports/work-orders.${format}?${query}`,
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `cris-work-orders.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed.");
    }
  }
  if (!workspace)
    return (
      <div className="erp-auth-screen">
        <section className="erp-panel erp-auth-panel">
          <h1>Your employee workspace</h1>
          <p role={error || workspaceError ? "alert" : "status"}>
            {error || workspaceError || "Loading your assigned work..."}
          </p>
          <button className="erp-btn primary" onClick={() => void load()}>
            Retry
          </button>
          <button className="erp-btn secondary" onClick={() => void signOut()}>
            Sign out
          </button>
        </section>
      </div>
    );
  return (
    <>
      <div aria-live="polite" className="erp-server-state">
        {(error || workspaceError) && (
          <p role="alert" className="erp-form-error">
            {error || workspaceError}
          </p>
        )}
        {busy && <p role="status">Saving securely. Please wait...</p>}
      </div>
      <ErpApp
        remote={{
          edit: setEditing,
          state: workspace,
          actorId: user.id,
          busy,
          action: (value) => void action(value),
          refresh: () => void load(),
          signOut: () => void signOut(),
          export: (format, orders) => void exportReport(format, orders),
          adminPanel: <AdminAccess onUpdated={() => load()} />,
        }}
      />
      {editing && workspace.orders.some(order =>
        order.recordId === editing.recordId && isConnectedOrderEditable(order)) && (
        <EditWorkOrder
          order={editing}
          onClose={() => setEditing(null)}
          onSaved={() => load()}
        />
      )}
    </>
  );
}
