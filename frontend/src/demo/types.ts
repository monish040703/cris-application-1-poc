export type DemoRole = "Admin" | "Accountant" | "Designer" | "Supervisor";
export type OrderStatus =
  | "Awaiting drawing"
  | "Pending approval"
  | "Drawing rejected"
  | "Ready for production"
  | "In production"
  | "Completed";
export type Page =
  | "Overview"
  | "Work orders"
  | "Customer POs"
  | "Drawing studio"
  | "Production"
  | "Activity"
  | "Foundation";

export interface ProductionTask {
  id: string;
  name: string;
  quantity: number;
  completed: number;
}

export interface Drawing {
  filename: string;
  revision: number;
  note: string;
  rejection?: string;
}

export interface WorkOrder {
  id: string;
  po: string;
  customer: string;
  project: string;
  quantity: number;
  due: string;
  value: number;
  priority: "Normal" | "High";
  status: OrderStatus;
  drawing?: Drawing;
  tasks: ProductionTask[];
}

export interface Activity {
  id: string;
  role: DemoRole;
  title: string;
  detail: string;
  time: string;
}

export interface DemoState {
  orders: WorkOrder[];
  activity: Activity[];
  notice: string;
  hasError: boolean;
}

export type DemoAction =
  | { type: "create"; order: Omit<WorkOrder, "id" | "status" | "tasks"> }
  | { type: "drawing"; id: string; filename: string; note: string }
  | { type: "review"; id: string; approve: boolean; reason: string }
  | { type: "task"; id: string; name: string; quantity: number }
  | { type: "quantity"; id: string; taskId: string; quantity: number }
  | { type: "reset" };

export function completed(order: WorkOrder): number {
  return order.tasks.reduce((sum, task) => sum + task.completed, 0);
}

export function progress(order: WorkOrder): number {
  return Math.round((completed(order) / order.quantity) * 100);
}

export function money(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);
}

export function dateLabel(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
  });
}
