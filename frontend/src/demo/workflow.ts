import { initialState } from "./data";
import { completed } from "./types";
import type { Activity, DemoAction, DemoState, WorkOrder } from "./types";

export function demoReducer(state: DemoState, action: DemoAction): DemoState {
  if (action.type === "reset")
    return {
      ...initialState(),
      notice: "Demo restored to the presentation starting point.",
    };
  const now = new Date();
  const activity = (
    role: Activity["role"],
    title: string,
    detail: string,
  ): Activity => ({
    id: crypto.randomUUID(),
    role,
    title,
    detail,
    time: now.toLocaleTimeString("en-IN", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }),
  });
  const success = (
    orders: WorkOrder[],
    event: Activity,
    notice: string,
  ): DemoState => ({
    orders,
    activity: [event, ...state.activity],
    notice,
    hasError: false,
  });
  const error = (notice: string): DemoState => ({
    ...state,
    notice: `${action.type === "create" ? "" : `${action.id}: `}${notice}`,
    hasError: true,
  });
  if (action.type === "create") {
    const order = action.order;
    if (
      !order.customer.trim() ||
      !order.project.trim() ||
      !order.po.trim() ||
      !order.due ||
      !Number.isInteger(order.quantity) ||
      order.quantity < 1 ||
      !Number.isFinite(order.value) ||
      order.value < 0
    )
      return error(
        "Enter a customer, PO, project, due date and a positive whole quantity.",
      );
    const next =
      Math.max(...state.orders.map((item) => Number(item.id.slice(3))), 1040) +
      1;
    const created: WorkOrder = {
      ...order,
      customer: order.customer.trim(),
      project: order.project.trim(),
      po: order.po.trim(),
      id: `WO-${next}`,
      status: "Awaiting drawing",
      tasks: [],
    };
    return success(
      [created, ...state.orders],
      activity(
        "Accountant",
        "PO & work order created",
        `${created.id} · ${created.customer} · ${created.quantity} units`,
      ),
      `${created.id} created. Switch to Designer to submit a drawing.`,
    );
  }
  const order = state.orders.find((item) => item.id === action.id);
  if (!order)
    return error("This work order was not found. Choose another order.");
  let updated: WorkOrder = order;
  let event: Activity;
  let notice: string;
  if (action.type === "drawing") {
    if (!["Awaiting drawing", "Drawing rejected"].includes(order.status))
      return error("This order is not awaiting a drawing.");
    if (!action.filename.trim()) return error("Choose a drawing file first.");
    const revision = (order.drawing?.revision ?? 0) + 1;
    updated = {
      ...order,
      status: "Pending approval",
      drawing: {
        filename: action.filename,
        revision,
        note: action.note.trim(),
      },
    };
    event = activity(
      "Designer",
      "Drawing submitted",
      `${order.id} · Revision ${revision} · ${action.filename}`,
    );
    notice = `${order.id} submitted. Switch to Admin to review the drawing.`;
  } else if (action.type === "review") {
    if (order.status !== "Pending approval" || !order.drawing)
      return error("Only a pending drawing can be reviewed.");
    if (!action.approve && !action.reason.trim())
      return error("Add a reason before rejecting the drawing.");
    updated = {
      ...order,
      status: action.approve ? "Ready for production" : "Drawing rejected",
      drawing: {
        ...order.drawing,
        rejection: action.approve ? undefined : action.reason.trim(),
      },
    };
    event = activity(
      "Admin",
      action.approve ? "Drawing approved" : "Drawing returned for revision",
      `${order.id} · ${action.approve ? "Released to production" : action.reason.trim()}`,
    );
    notice = action.approve
      ? `${order.id} approved. Switch to Supervisor to create a production task.`
      : `${order.id} returned to Designer with your feedback.`;
  } else if (action.type === "task") {
    if (!["Ready for production", "In production"].includes(order.status))
      return error("Production requires an approved drawing.");
    const remaining =
      order.quantity -
      order.tasks.reduce((sum, task) => sum + task.quantity, 0);
    if (
      !action.name.trim() ||
      !Number.isInteger(action.quantity) ||
      action.quantity < 1 ||
      action.quantity > remaining
    )
      return error(
        `Enter a task name and a whole quantity between 1 and ${remaining}.`,
      );
    updated = {
      ...order,
      tasks: [
        ...order.tasks,
        {
          id: crypto.randomUUID(),
          name: action.name.trim(),
          quantity: action.quantity,
          completed: 0,
        },
      ],
    };
    event = activity(
      "Supervisor",
      "Production task created",
      `${order.id} · ${action.name.trim()} · ${action.quantity} units`,
    );
    notice = `${order.id}: Task created. Record a completed quantity to update progress.`;
  } else {
    const task = order.tasks.find((item) => item.id === action.taskId);
    if (
      !["Ready for production", "In production"].includes(order.status) ||
      !task ||
      !Number.isInteger(action.quantity) ||
      action.quantity < 1 ||
      action.quantity > task.quantity - task.completed
    )
      return error(
        "Enter a positive whole quantity within the task’s remaining balance.",
      );
    const tasks = order.tasks.map((item) =>
      item.id === task.id
        ? { ...item, completed: item.completed + action.quantity }
        : item,
    );
    updated = { ...order, tasks };
    updated.status =
      completed(updated) === updated.quantity ? "Completed" : "In production";
    event = activity(
      "Supervisor",
      "Production update recorded",
      `${order.id} · +${action.quantity} units · ${completed(updated)} / ${order.quantity} complete`,
    );
    notice =
      updated.status === "Completed"
        ? `${order.id} is complete. The Admin overview is up to date.`
        : `${order.id}: ${action.quantity} units recorded. Work order progress updated immediately.`;
  }
  return success(
    state.orders.map((item) => (item.id === order.id ? updated : item)),
    event,
    notice,
  );
}
