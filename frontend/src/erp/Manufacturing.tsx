import { useEffect, useState } from "react";
import type { Dispatch, FormEvent } from "react";
import { eligibleFitters } from "../connectedWorkflow";
import { ForwardOrder } from "./ForwardOrder";
import { allowedDestinations, can, employee, fitterTime, isAssigned, shortTime, timerLabel, workStatus } from "./model";
import type { Action, Employee, ManufacturingCommand, Stage, State, WorkOrder } from "./model";

function useClock() {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(interval);
  }, []);
  return now;
}

type ActionProps = {
  state: State;
  actor: Employee;
  order: WorkOrder;
  dispatch: Dispatch<Action>;
};

const productionDestinations = [
  { stage: "Procurement", label: "Forward to Procurement" },
  { stage: "QC", label: "Forward to QC" },
  { stage: "Accounts", label: "Forward to Accountant" },
] as const;

export function ProductionHandoffs({ state, actor, order, dispatch }: ActionProps) {
  const [destination, setDestination] = useState<Stage | null>(null);
  if (!order.manufacturing || actor.role !== "Production") return null;
  const allowed = allowedDestinations(state, order, actor);
  const actions = productionDestinations.filter(({ stage }) => allowed.includes(stage));
  if (!actions.length) return null;
  return (
    <div className="erp-form-actions">
      {actions.map(({ stage, label }) => (
        <button key={stage} type="button" className="erp-btn primary" onClick={() => setDestination(stage)}>
          {label}
        </button>
      ))}
      {destination && allowed.includes(destination) && (
        <ForwardOrder
          orders={[order]}
          state={state}
          actor={actor}
          initialId={order.id}
          fixedDestination={destination}
          onPrepareDrawing={() => setDestination(null)}
          dispatch={dispatch}
          onClose={() => setDestination(null)}
        />
      )}
    </div>
  );
}

function FitterAllocation({ state, actor, order, dispatch }: ActionProps) {
  const flow = order.manufacturing;
  const connected = state.persistent && !state.clientPreview;
  const production = (!connected && actor.role === "MD") ||
    (actor.role === "Production" && flow?.productionId === actor.id && isAssigned(order, actor));
  if (flow?.phase !== "Allocation" || !flow.procurementCompletedAt || !production || !can(state, actor, "assign")) return null;
  const fitters = eligibleFitters(state.employees, actor.id);
  return (
    <section className="erp-action-panel">
      <form className="erp-form" onSubmit={(event) => {
        event.preventDefault();
        const values = new FormData(event.currentTarget);
        dispatch({
          type: "manufacturing",
          id: order.id,
          actorId: actor.id,
          command: { kind: "allocate", employeeId: String(values.get("fitter")), helpers: Number(values.get("helpers")) },
        });
      }}>
        <label>Fitter / Team<select name="fitter" required>
          <option value="">Select a Fitter</option>
          {fitters.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}
        </select></label>
        <label>Number of helpers<input name="helpers" type="number" min="0" step="1" defaultValue="0" required /></label>
        <button className="erp-btn primary" disabled={!fitters.length}>Allocate Fitter / Team</button>
      </form>
    </section>
  );
}

function FitterTimer({ state, actor, order, dispatch, now }: ActionProps & { now: number }) {
  const flow = order.manufacturing;
  const work = flow?.fitter;
  if (!flow || !work) return null;
  const md = actor.role === "MD";
  const connected = state.persistent && !state.clientPreview;
  const owns = isAssigned(order, actor);
  const production = md || (actor.role === "Production" && flow.productionId === actor.id);
  const button = (label: string, command: ManufacturingCommand) => (
    <button type="button" className="erp-btn primary"
      onClick={() => dispatch({ type: "manufacturing", id: order.id, actorId: actor.id, command })}>
      {label}
    </button>
  );
  return (
    <>
      <p>{employee(work.employeeId, state.employees).name} · {work.helpers} helpers required</p>
      <p>{work.status} · Elapsed Work Time <strong>{timerLabel(fitterTime(work, now))}</strong></p>
      {work.holdRequestedAt && <p>Hold requested {shortTime(work.holdRequestedAt)}</p>}
      <div className="erp-form-actions">
        {flow.phase === "Fitting" && (!connected && md || owns && actor.role === "Fitter") && <>
          {work.status === "Not Started" && button("Start Timer", { kind: "start" })}
          {["Paused — Work Switched", "On Hold — Approved", "Hold Rejected"].includes(work.status) &&
            button("Resume Timer", { kind: "resume" })}
          {work.status === "Active" && <>
            {button("Request Hold", { kind: "requestHold" })}
            {button("Complete Work", { kind: "complete" })}
          </>}
        </>}
        {work.status === "Hold Approval Pending" && production && can(state, actor, "holdApproval") && <>
          {button("Approve Hold", { kind: "approveHold" })}
          {button("Reject Hold", { kind: "rejectHold" })}
        </>}
      </div>
    </>
  );
}

export function ManufacturingActions({ state, actor, order, dispatch }: ActionProps) {
  const now = useClock();
  const flow = order.manufacturing;
  if (!flow) return null;
  const md = actor.role === "MD";
  const previewAdmin = md && (!state.persistent || state.clientPreview);
  const owns = isAssigned(order, actor);
  const send = (command: ManufacturingCommand) =>
    dispatch({ type: "manufacturing", id: order.id, actorId: actor.id, command });
  const button = (label: string, command: ManufacturingCommand) =>
    <button className="erp-btn primary" onClick={() => send(command)}>{label}</button>;
  function formData(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    return new FormData(event.currentTarget);
  }
  return <>
    <FitterAllocation state={state} actor={actor} order={order} dispatch={dispatch} />
    {flow.phase === "Procurement" && (previewAdmin || owns && actor.role === "Procurement") && can(state, actor, "forward") &&
      <section className="erp-action-panel">{button("Mark Procurement Completed", { kind: "procured" })}</section>}
    {flow.phase === "QC" && (previewAdmin || owns && actor.role === "QC") && can(state, actor, "forward") &&
      <section className="erp-action-panel">{button("Return Work Order to Production", { kind: "qcReturn" })}</section>}
    {flow.fitter && <section className="erp-action-panel">
      <h4>Fitter work</h4>
      <FitterTimer state={state} actor={actor} order={order} dispatch={dispatch} now={now} />
    </section>}
    {flow.phase === "Invoice / DC" && (previewAdmin || owns && actor.role === "Accounts") && can(state, actor, "billing") &&
      <section className="erp-action-panel">
        <h4>Invoice / DC</h4>
        <p>Enter an Invoice Number, a final DC Number, or both.</p>
        <form className="erp-form" onSubmit={(event) => {
          const values = formData(event);
          send({ kind: "close", invoice: String(values.get("invoice")), dc: String(values.get("dc")), dcDate: String(values.get("date")) });
        }}>
          <label>Invoice Number<input name="invoice" maxLength={100} /></label>
          <label>DC Number<input name="dc" maxLength={100} /></label>
          <label>DC Date<input name="date" type="date" /></label>
          <button className="erp-btn primary">Save &amp; Close Work Order</button>
        </form>
      </section>}
    {flow.closure && (md || actor.role === "Accounts" || can(state, actor, "billing")) &&
      <section className="erp-action-panel">
        <h4>Invoice / DC</h4>
        <p>Invoice Number {flow.closure.invoice || "—"} · DC Number {flow.closure.dc || "—"} {flow.closure.dcDate}</p>
        <p>Closed by {employee(flow.closure.actorId, state.employees).name} · {shortTime(flow.closure.at)}</p>
      </section>}
    {["Intake", "Drawing"].includes(flow.phase) && (owns || md) && can(state, actor, "edit") &&
      <details className="erp-action-panel"><summary>Edit Work Order</summary>
        <form className="erp-form" onSubmit={(event) => {
          const values = formData(event);
          send({ kind: "edit", project: String(values.get("project")), due: String(values.get("due")), priority: values.get("priority") === "Urgent" ? "Urgent" : "Regular" });
        }}>
          <label>Project<input name="project" defaultValue={order.project} required /></label>
          <label>Due date<input name="due" type="date" defaultValue={order.due} required /></label>
          <label>Priority<select name="priority" defaultValue={order.priority}><option>Regular</option><option>Urgent</option></select></label>
          <button className="erp-btn primary">Save changes</button>
        </form>
      </details>}
  </>;
}

const productionQueues: [string, (order: WorkOrder) => boolean][] = [
  ["Awaiting Procurement Approval", (o) => o.manufacturing?.phase === "Procurement approval"],
  ["Procurement In Progress", (o) => o.manufacturing?.phase === "Procurement"],
  ["Ready for Fitter Allocation", (o) => o.manufacturing?.phase === "Allocation"],
  ["Currently in Production", (o) => o.manufacturing?.phase === "Fitting" && o.manufacturing.fitter?.status !== "Hold Approval Pending"],
  ["Hold Requests", (o) => o.manufacturing?.fitter?.status === "Hold Approval Pending"],
  ["Fitter Work Completed", (o) => o.manufacturing?.phase === "Fitter completed"],
  ["Awaiting QC Return", (o) => o.manufacturing?.phase === "QC"],
  ["Ready for Accounts", (o) => o.manufacturing?.phase === "Ready for Accounts"],
];

export function ManufacturingBoard({ state, actor, orders, open, dispatch }: {
  state: State; actor: Employee; orders: WorkOrder[]; open: (id: string, tab?: string) => void;
  dispatch?: Dispatch<Action>;
}) {
  const now = useClock();
  const [scanMessage, setScanMessage] = useState("");
  const mine = orders.filter((order) => isAssigned(order, actor));
  const fitting = mine.filter((order) => order.manufacturing?.phase === "Fitting");
  const card = (o: WorkOrder) => <article key={o.id} className="erp-action-panel">
    <h4>{o.id} · {o.project}</h4>
    <p>{workStatus(o)} · {o.quantity} {o.unit}</p>
    {actor.role === "Fitter" && dispatch ? (
      <FitterTimer state={state} actor={actor} order={o} dispatch={dispatch} now={now} />
    ) : o.manufacturing?.fitter && <p>
      {employee(o.manufacturing.fitter.employeeId, state.employees).name} · {o.manufacturing.fitter.helpers} helpers · Elapsed Work Time {timerLabel(fitterTime(o.manufacturing.fitter, now))}
    </p>}
    <button className="erp-btn secondary" onClick={() => open(o.id)}>Open {o.id}</button>
    {dispatch && actor.role === "Production" && <>
      <ProductionHandoffs state={state} actor={actor} order={o} dispatch={dispatch} />
      <FitterAllocation state={state} actor={actor} order={o} dispatch={dispatch} />
    </>}
  </article>;
  if (actor.role === "Fitter") return <>
    <form className="erp-panel erp-form erp-preview-panel" onSubmit={(event) => {
      event.preventDefault();
      const reference = String(new FormData(event.currentTarget).get("reference")).trim().toLowerCase();
      const order = fitting.find((item) => item.id.toLowerCase() === reference);
      setScanMessage(order ? "" : "Choose a Work Order currently assigned to you.");
      if (order) open(order.id);
    }}>
      <label>Simulated QR scan<input name="reference" placeholder="Work Order reference" required /></label>
      <button className="erp-btn secondary">Select Work Order</button>
      {scanMessage && <p role="status">{scanMessage}</p>}
    </form>
    <section className="erp-panel erp-preview-panel"><h2>Currently Active Work Order</h2>
      {fitting.some((o) => o.manufacturing?.fitter?.status === "Active")
        ? fitting.filter((o) => o.manufacturing?.fitter?.status === "Active").map(card)
        : <p>No timer running.</p>}
    </section>
    <section className="erp-panel erp-preview-panel"><h2>Other Assigned Work Orders</h2>
      {fitting.filter((o) => o.manufacturing?.fitter?.status !== "Active").map(card)}
    </section>
  </>;
  if (actor.role === "Procurement" || actor.role === "QC" || actor.role === "Accounts") {
    const work = actor.role === "Accounts" ? orders.filter((o) => o.manufacturing?.closure || isAssigned(o, actor) && o.billingReady) : mine;
    return <section className="erp-panel erp-preview-panel"><h2>{actor.role === "Accounts" ? "Invoice / DC" : "Assigned Work Orders"}</h2>
      {work.length ? work.map(card) : <p>No Work Orders in this queue.</p>}
    </section>;
  }
  const queue = actor.role === "MD" ? orders : orders.filter((o) => o.manufacturing?.productionId === actor.id);
  const fitters = state.employees.filter((person) => person.role === "Fitter");
  return <>
    <div className="erp-preview-queues">{productionQueues.map(([title, matches]) => {
      const items = queue.filter(matches);
      return <section className="erp-panel erp-preview-panel" key={title}>
        <h2>{title} <small>{items.length}</small></h2>
        {items.map(card)}
      </section>;
    })}</div>
    {can(state, actor, "reports") && <section className="erp-panel erp-preview-panel">
      <h2>Fitter Time Overview</h2>
      <div className="erp-table-wrap"><table>
        <thead><tr><th>Fitter / Team</th><th>Current Work Order</th><th>Current Status</th><th>Total Active Time</th><th>Completed Work Orders</th></tr></thead>
        <tbody>{fitters.map((person) => {
          const assigned = queue.filter((o) => o.manufacturing?.fitter?.employeeId === person.id);
          const current = assigned.find((o) => o.manufacturing?.fitter?.status === "Active") ?? assigned.find((o) => o.manufacturing?.phase === "Fitting");
          return <tr key={person.id}><td>{person.name}</td><td>{current?.id ?? "—"}</td>
            <td>{current ? workStatus(current) : "—"}</td>
            <td><details><summary>{timerLabel(assigned.reduce((sum, o) => sum + fitterTime(o.manufacturing!.fitter!, now), 0))}</summary>
              {assigned.map((o) => <p key={o.id}>{o.id} · {timerLabel(fitterTime(o.manufacturing!.fitter!, now))}</p>)}
            </details></td>
            <td>{assigned.filter((o) => o.manufacturing?.fitter?.status === "Completed").length}</td></tr>;
        })}</tbody>
      </table></div>
    </section>}
  </>;
}
