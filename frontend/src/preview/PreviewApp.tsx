import { useReducer, useState } from "react";
import type { FormEvent } from "react";
import ErpApp from "../erp/App";
import { reducer } from "../erp/model";
import type { Action } from "../erp/model";
import { stagedPreviewState } from "./fixtures";
import { previewSession } from "./session";
import "./preview.css";

export default function PreviewApp() {
  const [session] = useState(() => previewSession(window.sessionStorage));
  const [employeeId, setEmployeeId] = useState(() => session.currentEmployee());
  const [invalid, setInvalid] = useState(false);
  const [state, dispatch] = useReducer(
    (current: ReturnType<typeof stagedPreviewState>, action: Action) =>
      action.type === "reset" ? stagedPreviewState() : reducer(current, action),
    undefined,
    stagedPreviewState,
  );
  const isActive = (id: string) => state.employees.some((employee) =>
    employee.id === id && employee.active !== false);
  const signOut = () => {
    session.signOut();
    setEmployeeId(null);
    setInvalid(false);
    dispatch({ type: "clear" });
  };

  if (employeeId && isActive(employeeId)) {
    return <ErpApp key={employeeId} preview={{ state, actorId: employeeId, action: dispatch, signOut }} />;
  }

  function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const id = session.signIn(String(values.get("username")), String(values.get("password")), isActive);
    setInvalid(!id);
    if (id) setEmployeeId(id);
  }

  return (
    <main className="cris-preview-login">
      <section className="cris-preview-sign-in" aria-labelledby="preview-title">
        <div className="erp-brand">
          <span className="erp-brand-mark" aria-hidden="true">c<span>+</span></span>
          <div><strong>cris<span>.</span></strong><small>MANUFACTURING ERP</small></div>
        </div>
        <p className="cris-preview-label">Client Preview</p>
        <h1 id="preview-title">Sign in to CRIS ERP</h1>
        <p>Use your fictional preview account to open your workspace.</p>
        <form onSubmit={signIn}>
          <label>Username<input name="username" autoComplete="username" required /></label>
          <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
          {invalid && <p role="alert">The username or password is incorrect, or the preview account is inactive.</p>}
          <button className="erp-btn primary" type="submit">Sign In</button>
        </form>
      </section>
    </main>
  );
}
