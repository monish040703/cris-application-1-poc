import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, authClient } from "./authClient";
import type { SessionUser } from "./authClient";
import { ConnectedWorkspace } from "./ConnectedWorkspace";
import "./erp/erp.css";

export default function AuthApp() {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [checking, setChecking] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [mode, setMode] = useState<"login" | "recover" | "reset">(() =>
    new URLSearchParams(window.location.hash.slice(1)).has("token")
      ? "reset"
      : "login",
  );
  const [resetToken] = useState(
    () => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "",
  );
  useEffect(() => {
    // Consume the recovery fragment into memory before any network calls.
    if (window.location.hash.includes("token="))
      window.history.replaceState(null, "", window.location.pathname);
    const controller = new AbortController();
    authClient
      .me(controller.signal)
      .then(setUser)
      .catch((e: unknown) => {
        if (e instanceof ApiError && e.status === 401) return;
        if (!(e instanceof DOMException && e.name === "AbortError"))
          setError(
            e instanceof Error ? e.message : "Unable to check your session.",
          );
      })
      .finally(() => {
        if (!controller.signal.aborted) setChecking(false);
      });
    return () => controller.abort();
  }, []);
  const expire = useCallback(() => {
    setUser(null);
    setError("Your session ended. Please sign in again.");
  }, []);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const form = e.currentTarget;
    const data = new FormData(form);
    const password = String(data.get("password") ?? "");
    try {
      if (mode === "reset") {
        await authClient.request("/auth/recovery/confirm", "POST", {
          token: resetToken,
          new_password: password,
        });
        setUser(null);
        setMode("login");
        setNotice("Password reset. Please sign in.");
      } else if (user?.must_change_password) {
        await authClient.request("/auth/change-password", "POST", {
          password,
          new_password: String(data.get("newPassword")),
        });
        setUser(null);
        setMode("login");
        setNotice("Password changed. Please sign in with your new password.");
      } else if (mode === "recover") {
        await authClient.request("/auth/recovery/request", "POST", {
          email: String(data.get("email")),
        });
        setNotice(
          "If your account is eligible, recovery instructions will be sent.",
        );
      } else {
        setUser(await authClient.login(String(data.get("username")).trim(), password));
      }
      form.reset();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  }
  if (checking)
    return (
      <div className="erp-auth-screen">
        <p role="status">Checking your employee session...</p>
      </div>
    );
  if (user && !user.must_change_password && mode !== "reset")
    return (
      <ConnectedWorkspace
        user={user}
        onExpired={expire}
        onSignedOut={(message) => {
          setUser(null);
          setNotice(message ?? "");
        }}
      />
    );
  return (
    <div className="erp-app">
      <main className="erp-auth-screen">
        <section className="erp-panel erp-auth-panel">
          <p className="erp-eyebrow">CRIS ENGINEERING</p>
          <h1>
            {mode === "reset"
              ? "Set a new password"
              : user
                ? "Change your initial password"
                : mode === "recover"
                  ? "Recover your account"
                  : "Employee sign in"}
          </h1>
          <p>
            {user
              ? "Choose a private password before accessing work."
              : "Use your individual employee account. Accounts are created by MD / Admin."}
          </p>
          {error && (
            <p className="erp-form-error" role="alert">
              {error}
            </p>
          )}
          {notice && (
            <p className="erp-notice" role="status">
              {notice}
            </p>
          )}
          <form className="erp-form" onSubmit={submit}>
            {!user && mode !== "reset" && (
              <label className="full">
                {mode === "recover" ? "Recovery email" : "Username"}
                <input
                  required
                  name={mode === "recover" ? "email" : "username"}
                  type={mode === "recover" ? "email" : "text"}
                  autoComplete={mode === "recover" ? "email" : "username"}
                  autoCapitalize="none"
                  spellCheck={false}
                  maxLength={254}
                />
              </label>
            )}
            {(user || mode !== "recover") && (
              <label className="full">
                {mode === "reset"
                  ? "New password"
                  : user
                    ? "Current password"
                    : "Password"}
                <input
                  required
                  name="password"
                  type="password"
                  autoComplete={
                    mode === "reset" ? "new-password" : "current-password"
                  }
                  minLength={mode === "reset" ? 12 : undefined}
                  maxLength={128}
                />
              </label>
            )}
            {user && mode !== "reset" && (
              <label className="full">
                New password
                <input
                  required
                  name="newPassword"
                  type="password"
                  autoComplete="new-password"
                  minLength={12}
                  maxLength={128}
                />
              </label>
            )}
            <button className="erp-btn primary full" disabled={busy}>
              {busy
                ? "Please wait..."
                : mode === "reset"
                  ? "Save new password"
                  : user
                    ? "Change password"
                    : mode === "recover"
                      ? "Send recovery instructions"
                      : "Sign in"}
            </button>
          </form>
          {!user && mode !== "login" && (
            <button
              className="erp-text-btn"
              onClick={() => {
                setMode("login");
                setError("");
              }}
            >
              Back to sign in
            </button>
          )}
          {!user && mode === "login" && (
            <button
              className="erp-text-btn"
              onClick={() => {
                setMode("recover");
                setError("");
              }}
            >
              Forgot password?
            </button>
          )}
          <p className="erp-muted">
            Keep passwords private. If you have no recovery email, contact your ERP Admin.
          </p>
        </section>
      </main>
    </div>
  );
}
