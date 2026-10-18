import { useReducer, useState } from "react";
import HealthCheck from "./HealthCheck";
import { initialState, presentationDate, roleInfo } from "./demo/data";
import { ActivityList, OrderTable, Overview, PoCards } from "./demo/Dashboard";
import {
  CreateOrderDialog,
  Dialog,
  OrderDetailDialog,
} from "./demo/OrderDialogs";
import type { DemoRole, OrderStatus, Page } from "./demo/types";
import { Icon } from "./demo/ui";
import { demoReducer } from "./demo/workflow";

const navigation: { page: Page; icon: string; roles?: DemoRole[] }[] = [
  { page: "Overview", icon: "grid" },
  { page: "Work orders", icon: "orders" },
  { page: "Customer POs", icon: "file", roles: ["Admin", "Accountant"] },
  { page: "Drawing studio", icon: "pen", roles: ["Admin", "Designer"] },
  { page: "Production", icon: "factory", roles: ["Admin", "Supervisor"] },
  { page: "Activity", icon: "clock" },
];
const statusOptions: OrderStatus[] = [
  "Awaiting drawing",
  "Pending approval",
  "Drawing rejected",
  "Ready for production",
  "In production",
  "Completed",
];

export default function App() {
  const [state, dispatch] = useReducer(demoReducer, undefined, initialState);
  const [role, setRole] = useState<DemoRole>("Admin");
  const [page, setPage] = useState<Page>("Overview");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("All statuses");
  const [selected, setSelected] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const info = roleInfo[role];
  const pendingCount = state.orders.filter(
    (order) => order.status === "Pending approval",
  ).length;
  const selectedOrder = state.orders.find((order) => order.id === selected);
  const commercial = role === "Admin" || role === "Accountant";

  function navigate(next: Page) {
    setPage(next);
    setSearch("");
    setStatus("All statuses");
    setMenuOpen(false);
  }

  const visibleOrders = state.orders.filter((order) => {
    const matches = `${order.id} ${order.customer} ${order.project} ${order.po}`
      .toLowerCase()
      .includes(search.toLowerCase());
    const inPage =
      page === "Drawing studio"
        ? ["Awaiting drawing", "Drawing rejected", "Pending approval"].includes(
            order.status,
          )
        : page === "Production"
          ? ["Ready for production", "In production", "Completed"].includes(
              order.status,
            )
          : true;
    return (
      matches &&
      inPage &&
      (status === "All statuses" || order.status === status)
    );
  });
  const heading =
    page === "Overview"
      ? "Workspace overview"
      : page === "Drawing studio"
        ? "Drawing studio & approvals"
        : page === "Production"
          ? "Production workspace"
          : page === "Customer POs"
            ? "Customer purchase orders"
            : page === "Activity"
              ? "Workspace activity"
              : page === "Foundation"
                ? "Foundation connectivity"
                : "Work order register";
  const description =
    page === "Drawing studio"
      ? "Bring every drawing from submission to an approved production handoff."
      : page === "Production"
        ? "Create batches, record quantities, and watch work order progress update."
        : page === "Customer POs"
          ? "Customer commitments, connected directly to their work orders."
          : page === "Activity"
            ? "A shared timeline of this presentation’s workflow. In memory only."
            : "Keep every customer commitment and production milestone in view.";

  return (
    <div className="app-shell">
      {menuOpen && (
        <button
          className="sidebar-scrim"
          aria-label="Close navigation"
          onClick={() => setMenuOpen(false)}
        />
      )}
      <aside className={`sidebar ${menuOpen ? "is-open" : ""}`}>
        <div className="brand">
          <span className="brand-mark">
            c<span>◆</span>
          </span>
          <div>
            <strong>
              cris<span>.</span>
            </strong>
            <small>ENGINEERING WORKSPACE</small>
          </div>
          <button
            className="mobile-close icon-button"
            aria-label="Close navigation"
            onClick={() => setMenuOpen(false)}
          >
            <Icon name="close" />
          </button>
        </div>
        <div className="workspace-selector">
          <span className="workspace-logo">CE</span>
          <div>
            <strong>Cris Engineering</strong>
            <small>Application 1 · POC</small>
          </div>
          <span className="workspace-dot" />
        </div>
        <p className="nav-label">WORKSPACE</p>
        <nav aria-label="Main navigation">
          {navigation
            .filter((item) => !item.roles || item.roles.includes(role))
            .map((item) => (
              <button
                key={item.page}
                className={`nav-item ${page === item.page ? "active" : ""}`}
                onClick={() => navigate(item.page)}
                aria-current={page === item.page ? "page" : undefined}
              >
                <Icon name={item.icon} />
                <span>{item.page}</span>
                {item.page === "Drawing studio" && pendingCount > 0 && (
                  <span className="nav-count">{pendingCount}</span>
                )}
              </button>
            ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="demo-guide">
            <span className="guide-dot" />
            <strong>One workflow. Four perspectives.</strong>
            <p>Switch roles to follow an order from PO to production.</p>
            <span>INTERACTIVE PRESENTATION</span>
          </div>
          <button
            className={`nav-item foundation-link ${page === "Foundation" ? "active" : ""}`}
            onClick={() => navigate("Foundation")}
          >
            <Icon name="settings" />
            <span>Foundation check</span>
          </button>
          <div className="sidebar-profile">
            <span className="avatar small">{info.initials}</span>
            <div>
              <strong>{info.name}</strong>
              <small>{role} · demo persona</small>
            </div>
            <span className="online-dot" />
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumbs">
            <button
              className="icon-button mobile-menu"
              onClick={() => setMenuOpen(true)}
              aria-label="Open navigation"
            >
              <Icon name="menu" />
            </button>
            <span>Workspace</span>
            <span className="breadcrumb-slash">/</span>
            <strong>{page}</strong>
          </div>
          <div className="header-tools">
            <span className="demo-pill">
              <span />
              DEMO WORKSPACE
            </span>
            <span className="avatar">{info.initials}</span>
          </div>
        </header>
        <main className="main-content">
          <div className="demo-banner">
            <span>
              <Icon name="shield" size={16} />
              <strong>Presentation demo</strong>
              <span className="banner-detail">
                Mock data · In-memory changes · Resets on reload · No
                authentication
              </span>
            </span>
            <button onClick={() => setResetting(true)}>
              <Icon name="reset" size={14} />
              Reset demo
            </button>
          </div>
          <div className="page-heading">
            <div>
              <p className="eyebrow">
                {presentationDate} <span className="dot-divider">/</span> DEMO
                SNAPSHOT
              </p>
              <h1>{heading}</h1>
              <p>{description}</p>
            </div>
            <label className="role-switch">
              <span>Explore as</span>
              <span className="role-select-wrap">
                <Icon name="shield" size={17} />
                <select
                  aria-label="Demo role"
                  value={role}
                  onChange={(event) => {
                    setRole(event.target.value as DemoRole);
                    setSelected(null);
                    navigate("Overview");
                  }}
                >
                  <option>Admin</option>
                  <option>Accountant</option>
                  <option>Designer</option>
                  <option>Supervisor</option>
                </select>
              </span>
            </label>
          </div>
          {page === "Overview" && (
            <section className="welcome-banner">
              <div>
                <span className="welcome-label">
                  {role.toUpperCase()} WORKSPACE
                </span>
                <h2>{info.title}</h2>
                <p>{info.intro}</p>
                <button
                  className="button welcome-button"
                  onClick={() =>
                    role === "Accountant"
                      ? setCreating(true)
                      : navigate(info.page)
                  }
                >
                  {info.action}
                  <Icon name="arrow" size={17} />
                </button>
              </div>
              <div className="welcome-art" aria-hidden="true">
                <div className="art-orbit orbit-one" />
                <div className="art-orbit orbit-two" />
                <span className="art-tile tile-one">
                  <Icon name="orders" size={32} />
                </span>
                <span className="art-tile tile-two">
                  <Icon name="factory" size={28} />
                </span>
                <span className="art-check">
                  <Icon name="check" size={24} />
                </span>
                <span className="art-caption">CONNECTED BY DESIGN</span>
              </div>
            </section>
          )}
          {state.notice && !selectedOrder && (
            <div
              className={`notice ${state.hasError ? "error-notice" : ""}`}
              role="status"
            >
              <Icon name={state.hasError ? "close" : "check"} size={18} />
              <span>{state.notice}</span>
            </div>
          )}
          {page === "Overview" ? (
            <Overview
              orders={state.orders}
              activity={state.activity}
              role={role}
              onOpen={setSelected}
              onNavigate={navigate}
            />
          ) : page === "Activity" ? (
            <section className="panel full-activity">
              <div className="panel-heading">
                <div>
                  <h2>Activity timeline</h2>
                  <p>
                    Includes seeded examples and actions taken in this browser
                    session.
                  </p>
                </div>
                <span className="subtle-pill">
                  {state.activity.length} EVENTS
                </span>
              </div>
              <ActivityList activity={state.activity} />
            </section>
          ) : page === "Foundation" ? (
            <section className="panel foundation-panel">
              <p className="muted">
                Optional existing health check. The presentation demo works
                independently of these services.
              </p>
              <HealthCheck />
            </section>
          ) : (
            <>
              <section className="panel list-panel">
                <div className="list-toolbar">
                  <label className="search-field">
                    <Icon name="search" size={18} />
                    <input
                      aria-label="Search work orders"
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="Search orders, customers or projects…"
                    />
                  </label>
                  {page !== "Customer POs" && (
                    <select
                      className="status-select"
                      aria-label="Filter by status"
                      value={status}
                      onChange={(event) => setStatus(event.target.value)}
                    >
                      <option>All statuses</option>
                      {statusOptions.map((item) => (
                        <option key={item}>{item}</option>
                      ))}
                    </select>
                  )}
                  {role === "Accountant" && (
                    <button
                      className="button primary"
                      onClick={() => setCreating(true)}
                    >
                      <Icon name="plus" size={17} />
                      Create PO & work order
                    </button>
                  )}
                </div>
                {page !== "Customer POs" && (
                  <OrderTable
                    orders={visibleOrders}
                    role={role}
                    onOpen={setSelected}
                  />
                )}
              </section>
              {page === "Customer POs" && commercial && (
                <PoCards orders={visibleOrders} onOpen={setSelected} />
              )}
              <p className="list-caption">
                {visibleOrders.length} demo{" "}
                {page === "Customer POs" ? "purchase orders" : "work orders"}{" "}
                <span className="dot-divider">·</span> Select a work order to
                open its workspace
              </p>
            </>
          )}
          <footer className="page-footer">
            <span>
              <strong>cris.</strong> Engineering, connected.
            </span>
            <span>
              Application 1 <span className="dot-divider">·</span> Frontend
              proof of concept
            </span>
          </footer>
        </main>
      </div>
      {resetting && (
        <Dialog
          title="Reset presentation demo?"
          subtitle="Restore sample data"
          onClose={() => setResetting(false)}
        >
          <p className="muted">
            This will clear changes from this browser session and restore the
            six sample work orders. No database records are affected.
          </p>
          <div className="dialog-actions" style={{ marginTop: 24 }}>
            <button
              className="button secondary"
              onClick={() => setResetting(false)}
            >
              Keep my changes
            </button>
            <button
              className="button primary"
              onClick={() => {
                dispatch({ type: "reset" });
                setRole("Admin");
                setSelected(null);
                setCreating(false);
                setResetting(false);
                navigate("Overview");
              }}
            >
              Restore demo data
            </button>
          </div>
        </Dialog>
      )}
      {creating && role === "Accountant" && (
        <CreateOrderDialog
          dispatch={dispatch}
          onClose={() => setCreating(false)}
        />
      )}
      {selectedOrder && (
        <OrderDetailDialog
          key={`${selectedOrder.id}-${role}`}
          order={selectedOrder}
          role={role}
          dispatch={dispatch}
          onClose={() => setSelected(null)}
          notice={state.notice.includes(selectedOrder.id) ? state.notice : ""}
          hasError={state.hasError}
        />
      )}
    </div>
  );
}
