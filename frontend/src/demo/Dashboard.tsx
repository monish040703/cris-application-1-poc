import { roleInfo } from "./data";
import type { Activity, DemoRole, Page, WorkOrder } from "./types";
import { completed, dateLabel, money, progress } from "./types";
import { Icon, ProgressBar, StatusBadge } from "./ui";

export function OrderTable({
  orders,
  role,
  onOpen,
}: {
  orders: WorkOrder[];
  role: DemoRole;
  onOpen: (id: string) => void;
}) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Work order / project</th>
            <th>Customer</th>
            <th>Status</th>
            <th>Progress</th>
            <th>Due date</th>
            <th>
              <span className="sr-only">Open</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {orders.map((order) => (
            <tr key={order.id}>
              <td>
                <button className="order-link" onClick={() => onOpen(order.id)}>
                  {order.id}
                  {order.priority === "High" && (
                    <span className="priority-dot" title="High priority" />
                  )}
                </button>
                <span className="cell-secondary">{order.project}</span>
              </td>
              <td>
                <span className="customer-name">{order.customer}</span>
                <span className="cell-secondary">{order.po}</span>
              </td>
              <td>
                <StatusBadge status={order.status} />
              </td>
              <td className="progress-cell">
                <ProgressBar value={progress(order)} />
                <span className="cell-secondary">
                  {completed(order)} / {order.quantity} units
                </span>
              </td>
              <td className="date-cell">
                {dateLabel(order.due)}
                <span className="cell-secondary">{order.due.slice(0, 4)}</span>
              </td>
              <td>
                <button
                  className="row-open"
                  onClick={() => onOpen(order.id)}
                  aria-label={`Open ${order.id} as ${role}`}
                >
                  <Icon name="arrow" size={18} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {orders.length === 0 && (
        <div className="empty-state">
          <Icon name="orders" size={30} />
          <h3>No matching work orders</h3>
          <p>Try another search or status filter.</p>
        </div>
      )}
    </div>
  );
}

export function ActivityList({
  activity,
  compact = false,
}: {
  activity: Activity[];
  compact?: boolean;
}) {
  return (
    <div className={`activity-list ${compact ? "compact" : ""}`}>
      {activity.map((event) => (
        <div className="activity-item" key={event.id}>
          <span className={`activity-marker ${event.role.toLowerCase()}`}>
            <Icon
              name={
                event.role === "Admin"
                  ? "check"
                  : event.role === "Designer"
                    ? "pen"
                    : event.role === "Supervisor"
                      ? "factory"
                      : "file"
              }
              size={15}
            />
          </span>
          <div>
            <strong>{event.title}</strong>
            <p>{event.detail}</p>
            <span>
              {event.role} <span className="dot-divider">·</span> {event.time}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

export function Overview({
  orders,
  activity,
  role,
  onOpen,
  onNavigate,
}: {
  orders: WorkOrder[];
  activity: Activity[];
  role: DemoRole;
  onOpen: (id: string) => void;
  onNavigate: (page: Page) => void;
}) {
  const pending = orders.filter((order) => order.status === "Pending approval");
  const production = orders.filter((order) =>
    ["Ready for production", "In production"].includes(order.status),
  );
  const finished = orders.filter((order) => order.status === "Completed");
  const drawing = orders.filter((order) =>
    ["Awaiting drawing", "Drawing rejected"].includes(order.status),
  );
  const info = roleInfo[role];
  const needsAttention =
    role === "Admin"
      ? pending
      : role === "Designer"
        ? drawing
        : role === "Supervisor"
          ? production
          : orders.filter((order) => order.status === "Awaiting drawing");
  const stats = [
    {
      label: "Total work orders",
      value: orders.length,
      note: "Across the demo workspace",
      icon: "orders",
      tone: "indigo",
    },
    {
      label: role === "Designer" ? "Drawings to submit" : "Awaiting approval",
      value: role === "Designer" ? drawing.length : pending.length,
      note:
        role === "Designer"
          ? "New drawings & revisions"
          : "Drawings ready for a decision",
      icon: "pen",
      tone: "amber",
    },
    {
      label: "Production pipeline",
      value: production.length,
      note: `${orders.filter((order) => order.status === "In production").length} currently on the shop floor`,
      icon: "factory",
      tone: "blue",
    },
    {
      label: "Completed orders",
      value: finished.length,
      note: `${orders.reduce((sum, order) => sum + completed(order), 0)} total units completed`,
      icon: "check",
      tone: "green",
    },
  ];
  return (
    <>
      <div className="stats-grid">
        {stats.map((stat) => (
          <section className="stat-card" key={stat.label}>
            <div className="stat-top">
              <span>{stat.label}</span>
              <span className={`stat-icon ${stat.tone}`}>
                <Icon name={stat.icon} />
              </span>
            </div>
            <strong className="stat-value">
              {String(stat.value).padStart(2, "0")}
            </strong>
            <p>{stat.note}</p>
          </section>
        ))}
      </div>
      <div className="overview-grid">
        <section className="panel orders-panel">
          <div className="panel-heading">
            <div>
              <h2>Work order overview</h2>
              <p>From customer commitment to finished production</p>
            </div>
            <button
              className="text-button"
              onClick={() => onNavigate("Work orders")}
            >
              View all orders <Icon name="arrow" size={16} />
            </button>
          </div>
          <OrderTable orders={orders.slice(0, 5)} role={role} onOpen={onOpen} />
        </section>
        <section className="panel attention-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">YOUR NEXT MOVE</span>
              <h2>
                {role === "Admin"
                  ? "Decisions that move work forward"
                  : role === "Supervisor"
                    ? "Ready for the shop floor"
                    : role === "Designer"
                      ? "Your design queue"
                      : "Orders ready for design"}
              </h2>
            </div>
          </div>
          <div className="attention-list">
            {needsAttention.slice(0, 3).map((order) => (
              <button
                className="attention-item"
                key={order.id}
                onClick={() => onOpen(order.id)}
              >
                <span className="attention-file">
                  <Icon name={role === "Supervisor" ? "factory" : "file"} />
                </span>
                <span>
                  <strong>{order.id}</strong>
                  <small>{order.project}</small>
                  <span className="attention-tag">
                    {role === "Admin"
                      ? "Review drawing"
                      : role === "Designer"
                        ? "Submit drawing"
                        : role === "Supervisor"
                          ? "Update production"
                          : "Awaiting design"}{" "}
                    <Icon name="arrow" size={13} />
                  </span>
                </span>
              </button>
            ))}
            {needsAttention.length === 0 && (
              <div className="all-clear">
                <Icon name="check" size={28} />
                <strong>All caught up</strong>
                <p>No orders need your action right now.</p>
              </div>
            )}
          </div>
          <div className="role-note">
            <Icon name="shield" size={18} />
            <p>
              <strong>{role} workspace</strong>
              <br />
              {info.intro}
            </p>
          </div>
        </section>
      </div>
      <div className="bottom-grid">
        <section className="panel pipeline-panel">
          <div className="panel-heading">
            <div>
              <h2>A connected production journey</h2>
              <p>Every handoff, one shared work order</p>
            </div>
            <span className="subtle-pill">LIVE DEMO</span>
          </div>
          <div className="pipeline">
            {[
              {
                title: "Order capture",
                sub: "Accountant",
                icon: "file",
                count: orders.length,
              },
              {
                title: "Drawing & review",
                sub: "Designer → Admin",
                icon: "pen",
                count: drawing.length + pending.length,
              },
              {
                title: "Production",
                sub: "Supervisor",
                icon: "factory",
                count: production.length,
              },
              {
                title: "Completed",
                sub: "Admin visibility",
                icon: "check",
                count: finished.length,
              },
            ].map((step, index) => (
              <div className="pipeline-step" key={step.title}>
                <span className={`pipeline-icon step-${index}`}>
                  <Icon name={step.icon} />
                </span>
                <strong>{step.title}</strong>
                <small>{step.sub}</small>
                <span className="pipeline-count">
                  {step.count} {step.count === 1 ? "order" : "orders"}
                  {index === 0 ? " captured" : ""}
                </span>
              </div>
            ))}
          </div>
        </section>
        <section className="panel activity-panel">
          <div className="panel-heading">
            <div>
              <h2>Recent activity</h2>
              <p>Latest demo workspace updates</p>
            </div>
            <button
              className="text-button"
              onClick={() => onNavigate("Activity")}
            >
              View all
            </button>
          </div>
          <ActivityList activity={activity.slice(0, 3)} compact />
        </section>
      </div>
    </>
  );
}

export function PoCards({
  orders,
  onOpen,
}: {
  orders: WorkOrder[];
  onOpen: (id: string) => void;
}) {
  return (
    <div className="po-grid">
      {orders.map((order) => (
        <article className="panel po-card" key={order.id}>
          <div className="section-line">
            <span className="file-icon">
              <Icon name="file" />
            </span>
            <span className="subtle-pill">CUSTOMER PO</span>
          </div>
          <h2>{order.po}</h2>
          <p>{order.customer}</p>
          <div className="po-value">{money(order.value)}</div>
          <div className="section-line">
            <span>{order.quantity} units</span>
            <span>Due {dateLabel(order.due)}</span>
          </div>
          <button className="text-button" onClick={() => onOpen(order.id)}>
            Linked work order {order.id}
            <Icon name="arrow" size={16} />
          </button>
        </article>
      ))}
    </div>
  );
}
