// Real, isolated Chrome sign-in smoke. Run after mac_smoke.py rotates the temporary Admin password.
import { spawn } from "node:child_process";
import { createHash, X509Certificate } from "node:crypto";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { once } from "node:events";
import { tmpdir } from "node:os";
import { join } from "node:path";

const data = new URL("../../.local/mac-dev/", import.meta.url);
const credentials = JSON.parse(await readFile(new URL("admin.json", data), "utf8"));
const cert = new X509Certificate(await readFile(new URL("tls-cert.pem", data)));
const pin = createHash("sha256")
  .update(cert.publicKey.export({ type: "spki", format: "der" })).digest("base64");
const profile = await mkdtemp(join(tmpdir(), "cris-mac-chrome-"));
const chrome = spawn(process.env.CRIS_CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [
  "--headless=new", "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
  "--no-first-run", "--disable-background-networking",
  "--user-data-dir=" + profile, "--ignore-certificate-errors-spki-list=" + pin, "about:blank",
], { stdio: "ignore" });
let ws;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

try {
  let endpoint;
  for (let attempt = 0; !endpoint && attempt < 100; attempt++) {
    try {
      const port = (await readFile(join(profile, "DevToolsActivePort"), "utf8")).split("\n")[0];
      const targets = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
      endpoint = targets.find(target => target.type === "page")?.webSocketDebuggerUrl;
    } catch {
      await sleep(100);
    }
  }
  if (!endpoint) throw new Error("Chrome debugger unavailable");
  ws = new WebSocket(endpoint);
  await once(ws, "open");
  let next = 0;
  const pending = new Map();
  ws.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    const job = pending.get(message.id);
    if (!job) return;
    pending.delete(message.id);
    if (message.error) job.reject(new Error("Chrome protocol request failed"));
    else job.resolve(message.result);
  });
  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++next;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
  async function evaluate(fn, ...args) {
    const result = await call("Runtime.evaluate", {
      expression: `(${fn})(...${JSON.stringify(args)})`, returnByValue: true, awaitPromise: true,
    });
    if (result.exceptionDetails) throw new Error("Browser expression failed");
    return result.result.value;
  }
  async function waitFor(fn, description) {
    for (let attempt = 0; attempt < 100; attempt++) {
      if (await evaluate(fn)) return;
      await sleep(100);
    }
    throw new Error(description);
  }
  await call("Page.navigate", { url: "https://127.0.0.1:5443" });
  await waitFor(() => !!document.querySelector("input[name=username]"), "No real sign-in form");
  await evaluate(({ username, password }) => {
    const form = document.querySelector("input[name=username]").form;
    form.elements.username.value = username;
    form.elements.password.value = password;
    form.requestSubmit();
  }, credentials);
  const inWorkspace = () => document.body.innerText.includes("Server-connected workspace");
  await waitFor(inWorkspace, "Admin login did not open the workspace");
  await evaluate(() => { document.documentElement.dataset.crisSmokeBeforeReload = "yes"; });
  await call("Page.reload", { ignoreCache: true });
  await waitFor(() => !document.documentElement.dataset.crisSmokeBeforeReload &&
    document.body.innerText.includes("Server-connected workspace"), "Session was not restored after reload");
  if (!(await evaluate(() => [...document.querySelectorAll("nav button")]
      .some(button => button.textContent.trim() === "Employees & permissions")))) {
    throw new Error("Admin navigation missing");
  }
  await evaluate(() => [...document.querySelectorAll("button")]
    .find(button => button.textContent.trim() === "Sign out").click());
  await waitFor(() => document.body.innerText.includes("Signed out."), "Server sign-out was not confirmed");
  const status = await evaluate(async () => (await fetch("/api/v1/auth/me")).status);
  if (status !== 401) throw new Error("Signed-out browser session was still authorized");
  console.log("PASS Chrome real-mode login, Admin navigation, session refresh and logout");
} finally {
  ws?.close();
  if (chrome.exitCode === null) {
    chrome.kill();
    await once(chrome, "exit");
  }
  await rm(profile, { recursive: true, force: true });
}
