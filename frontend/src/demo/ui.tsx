import type { OrderStatus } from "./types";

const paths: Record<string, string> = {
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  orders: "M8 3h8v4H8z M6 5H4v16h16V5h-2 M8 12h8 M8 16h5",
  file: "M14 2H5v20h14V7z M14 2v6h5 M8 12h8 M8 16h5",
  pen: "M15 4l5 5 M4 20l5-1L21 7l-5-5L4 14z",
  factory: "M3 21V10l6 3V8l6 4V3h4v18z M7 17h1 M11 17h1 M15 17h1",
  clock: "M12 8v5l3 2 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
  arrow: "M5 12h14 M14 7l5 5-5 5",
  plus: "M12 5v14 M5 12h14",
  check: "M5 12l4 4L19 6",
  search: "M21 21l-5-5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
  chevron: "M8 10l4 4 4-4",
  reset: "M3 10a9 9 0 1 1 0 5 M3 4v6h6",
  close: "M6 6l12 12 M6 18L18 6",
  menu: "M4 6h16 M4 12h16 M4 18h16",
  shield: "M12 2l9 4v6c0 5-9 10-9 10S3 17 3 12V6z M8 12l3 3 5-6",
  settings: "M12 8v8 M8 12h8 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
};

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name] ?? paths.grid} />
    </svg>
  );
}

export function StatusBadge({ status }: { status: OrderStatus }) {
  const tone =
    status === "Completed"
      ? "green"
      : status === "In production"
        ? "blue"
        : status === "Pending approval"
          ? "amber"
          : status === "Drawing rejected"
            ? "red"
            : status === "Ready for production"
              ? "purple"
              : "neutral";
  return (
    <span className={`status-badge ${tone}`}>
      <span />
      {status}
    </span>
  );
}

export function ProgressBar({
  value,
  label = true,
}: {
  value: number;
  label?: boolean;
}) {
  return (
    <div className="progress-wrap">
      <div
        className="progress-track"
        role="progressbar"
        aria-label="Work order progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={value}
      >
        <span style={{ width: `${value}%` }} />
      </div>
      {label && <span className="progress-number">{value}%</span>}
    </div>
  );
}
