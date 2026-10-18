import { useEffect, useState } from "react";
import { checkHealth } from "./api";
import type { CheckState } from "./api";

export default function HealthCheck() {
  const [attempt, setAttempt] = useState(0);
  const [api, setApi] = useState<CheckState>("checking");
  const [database, setDatabase] = useState<CheckState>("checking");

  useEffect(() => {
    const controller = new AbortController();
    void checkHealth("live", controller.signal).then((state) => {
      if (!controller.signal.aborted) setApi(state);
    });
    void checkHealth("ready", controller.signal).then((state) => {
      if (!controller.signal.aborted) setDatabase(state);
    });
    return () => controller.abort();
  }, [attempt]);

  function retry() {
    setApi("checking");
    setDatabase("checking");
    setAttempt((previous) => previous + 1);
  }

  return (
    <section className="health-check">
      <p className="eyebrow">Cris Application 1 · POC</p>
      <h1>Foundation connectivity</h1>
      <p>
        Check that the application can reach its API and development database.
      </p>
      <dl aria-live="polite">
        <div>
          <dt>API</dt>
          <dd data-state={api}>{api}</dd>
        </div>
        <div>
          <dt>Database</dt>
          <dd data-state={database}>{database}</dd>
        </div>
      </dl>
      <button
        onClick={retry}
        disabled={api === "checking" || database === "checking"}
      >
        Check again
      </button>
    </section>
  );
}
