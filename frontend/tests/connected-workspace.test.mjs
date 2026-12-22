import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

const source = await readFile(new URL("../src/ConnectedWorkspace.tsx", import.meta.url), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    jsx: ts.JsxEmit.ReactJSX,
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;
const loadComponent = new Function("require", "exports", "window", compiled);

function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => {
    resolve = success;
    reject = failure;
  });
  return { promise, resolve, reject };
}

class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function harness(t) {
  const states = [];
  const pending = [];
  const successfulSignOuts = [];
  let logoutError;
  let expired = 0, cursor = 0, mount;
  const jsx = (type, props) => ({ type, ...props });
  const modules = {
    react: {
      useState(initial) {
        const i = cursor++;
        if (!(i in states)) states[i] = initial;
        return [states[i], value => {
          states[i] = typeof value === "function" ? value(states[i]) : value;
        }];
      },
      useRef(initial) {
        const i = cursor++;
        return states[i] ??= { current: initial };
      },
      useCallback: callback => callback,
      useEffect: effect => { mount ??= effect; },
    },
    "react/jsx-runtime": { jsx, jsxs: jsx, Fragment: "fragment" },
    "./authClient": {
      ApiError,
      authClient: {
        request(path) {
          assert.equal(path, "/workspace");
          const request = deferred();
          pending.push(request);
          return request.promise;
        },
        async logout() {
          if (logoutError) throw logoutError;
        },
      },
    },
    "./erp/App": { default: "erp-app" },
    "./EditWorkOrder": { EditWorkOrder: "edit-order" },
    "./AdminAccess": { AdminAccess: "admin-access" },
    "./connectedWorkflow": {},
  };
  const exports = {};
  loadComponent(name => modules[name], exports, { setInterval: () => 1, clearInterval() {} });
  function render() {
    cursor = 0;
    return exports.ConnectedWorkspace({
      user: { id: "designer" },
      onExpired: () => { expired++; },
      onSignedOut: message => successfulSignOuts.push(message),
    });
  }
  render();
  t.after(mount());
  return {
    pending, render, successfulSignOuts,
    remote: () => render().children[1].remote,
    get expired() { return expired; },
    set logoutError(error) { logoutError = error; },
  };
}

const workspace = { actorId: "designer", persistent: true, employees: [{ id: "designer" }], orders: [] };
const settle = () => new Promise(resolve => setImmediate(resolve));

test("workspace retry clears only after a good reload and ignores older failures", async (t) => {
  const h = harness(t);
  h.pending[0].resolve(workspace);
  await settle();
  h.remote().refresh();
  h.pending[1].reject(new Error("Connection failed"));
  await settle();
  assert.match(JSON.stringify(h.render()), /Connection failed/);

  h.remote().refresh();
  h.remote().refresh();
  h.pending[3].resolve(workspace);
  await settle();
  h.pending[2].reject(new ApiError(401, "Old response"));
  await settle();
  assert.equal(h.expired, 0);
  assert.doesNotMatch(JSON.stringify(h.render()), /Connection failed|Old response/);
});

test("an older success cannot clear a newer error and logout can be retried", async (t) => {
  const h = harness(t);
  h.pending[0].resolve(workspace);
  await settle();
  h.remote().refresh();
  h.remote().refresh();
  h.pending[2].reject(new Error("Still unavailable"));
  h.pending[1].resolve(workspace);
  await settle();
  assert.match(JSON.stringify(h.render()), /Still unavailable/);

  h.logoutError = new ApiError(503, "Unavailable");
  await h.remote().signOut();
  assert.deepEqual(h.successfulSignOuts, []);
  assert.match(JSON.stringify(h.render()), /Server sign-out could not be confirmed/);
  h.remote().refresh();
  h.pending[3].resolve(workspace);
  await settle();
  assert.match(JSON.stringify(h.render()), /Server sign-out could not be confirmed/);
  h.logoutError = undefined;
  await h.remote().signOut();
  assert.deepEqual(h.successfulSignOuts, ["Signed out."]);
});
