import { lazy, Suspense } from "react";

const PreviewApp = import.meta.env.VITE_APP_MODE === "demo"
  ? lazy(() => import("./preview/PreviewApp"))
  : null;
const AuthApp = import.meta.env.VITE_APP_MODE === "real"
  ? lazy(() => import("./AuthApp"))
  : null;

export default function ErpEntry() {
  const App = PreviewApp ?? AuthApp;
  if (!App) return <main><h1>CRIS Manufacturing ERP</h1><p>Application mode is not configured.</p></main>;
  return <Suspense fallback={<p>Loading CRIS ERP…</p>}><App /></Suspense>;
}
