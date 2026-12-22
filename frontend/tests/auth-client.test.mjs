import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";
const source = (
  await readFile(new URL("../src/authClient.ts", import.meta.url), "utf8")
).replaceAll("import.meta.env", "({})");
const js = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;
const { AuthClient, ApiError, publicApiBase } = await import(
  "data:text/javascript;base64," + Buffer.from(js).toString("base64")
);
const csrf = "a".repeat(43),
  rotated = "b".repeat(43);
const json = (body, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
function fake(t, responses) {
  const old = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    const response = responses.shift();
    if (response instanceof Error) throw response;
    if (!response) throw new Error("Unexpected request");
    return response;
  };
  t.after(() => {
    globalThis.fetch = old;
  });
  return calls;
}

test("session client permits only credential-free same-origin API paths", () => {
  assert.equal(publicApiBase("/api/v1/"), "/api/v1");
  for (const value of [
    "https://backend.test/api",
    "//evil.test",
    "/api?secret=x",
    "/api#token",
    "/api\\other",
  ])
    assert.throws(() => publicApiBase(value));
});
test("me uses cookie credentials and no cache without creating CSRF sessions", async (t) => {
  const calls = fake(t, [json({ id: "employee" })]);
  const client = new AuthClient("/api/v1");
  assert.deepEqual(await client.me(), { id: "employee" });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].options.credentials, "same-origin");
  assert.equal(calls[0].options.cache, "no-store");
});
test("login obtains CSRF and rotates the token used by subsequent mutations", async (t) => {
  const calls = fake(t, [
    json({ csrf_token: csrf }),
    json({ user: { id: "employee" }, csrf_token: rotated }),
    new Response(null, { status: 204 }),
  ]);
  const client = new AuthClient("/api/v1");
  await client.login("employee@example.test", "unit fixture password");
  await client.request("/auth/logout", "POST");
  assert.equal(calls[1].options.headers["X-CSRF-Token"], csrf);
  assert.equal(calls[2].options.headers["X-CSRF-Token"], rotated);
  assert.equal(calls[1].options.credentials, "same-origin");
});
test("a rejected mutation is never automatically replayed", async (t) => {
  const calls = fake(t, [
    json({ csrf_token: csrf }),
    json({ detail: "Invalid request token" }, 403),
  ]);
  const client = new AuthClient("/api/v1");
  await assert.rejects(
    client.request("/work-orders", "POST", { request_id: "one" }),
    (e) => e instanceof ApiError && e.status === 403,
  );
  assert.equal(calls.length, 2);
});
test("HTML proxy errors never become employee-facing error details", async (t) => {
  fake(t, [new Response("<html>private stack trace</html>", { status: 503 })]);
  const client = new AuthClient("/api/v1");
  await assert.rejects(
    client.me(),
    (e) => !e.message.includes("private stack trace"),
  );
});
test("malformed CSRF responses fail before a mutation", async (t) => {
  const calls = fake(t, [json({ csrf_token: "short" })]);
  const client = new AuthClient("/api/v1");
  await assert.rejects(client.request("/auth/login", "POST", {}));
  assert.equal(calls.length, 1);
});
test("reauthentication token rotation does not rely on client-supplied roles", async (t) => {
  const calls = fake(t, [
    json({ csrf_token: csrf }),
    json({ csrf_token: rotated }),
    new Response(null, { status: 204 }),
  ]);
  const client = new AuthClient("/api/v1");
  await client.reauthenticate("unit fixture password");
  await client.request("/users", "POST", {});
  assert.deepEqual(JSON.parse(calls[1].options.body), {
    password: "unit fixture password",
  });
  assert.equal(calls[2].options.headers["X-CSRF-Token"], rotated);
});
test("private drawing requests use authenticated same-origin fetch", async (t) => {
  const calls = fake(t, [new Response(new Uint8Array([1, 2, 3]))]);
  const client = new AuthClient("/api/v1");
  assert.equal(
    (await client.download("/api/v1/work-orders/id/files/file")).size,
    3,
  );
  assert.equal(calls[0].options.credentials, "same-origin");
  assert.equal(calls[0].options.cache, "no-store");
  await assert.rejects(client.download("https://public-bucket.test/file"));
});
test("failed logout discards the old CSRF token without claiming server revocation", async (t) => {
  const calls = fake(t, [
    json({ csrf_token: csrf }),
    json({ detail: "unavailable" }, 503),
    json({ csrf_token: rotated }),
    new Response(null, { status: 204 }),
  ]);
  const client = new AuthClient("/api/v1");
  await assert.rejects(client.logout());
  await client.logout();
  assert.equal(calls[2].url, "/api/v1/auth/csrf");
  assert.equal(calls[3].options.headers["X-CSRF-Token"], rotated);
});

test("logout refreshes a cached token rotated elsewhere and awaits acknowledgment", async (t) => {
  const calls = fake(t, [
    json({ csrf_token: csrf }),
    json({ user: { id: "employee" }, csrf_token: rotated }),
    json({ csrf_token: "c".repeat(43) }),
    new Response(null, { status: 204 }),
    json({ detail: "Authentication required" }, 401),
  ]);
  const client = new AuthClient("/api/v1");
  await client.login("employee@example.test", "unit fixture password");
  await client.logout();
  assert.equal(calls[2].url, "/api/v1/auth/csrf");
  assert.equal(calls[3].options.headers["X-CSRF-Token"], "c".repeat(43));
  await assert.rejects(client.me(), (e) => e instanceof ApiError && e.status === 401);
});

test("a rejected or unexpected logout response cannot report success", async (t) => {
  const calls = fake(t, [
    json({ csrf_token: csrf }),
    json({ detail: "Invalid request token" }, 403),
    json({ csrf_token: rotated }),
    json({ status: "unexpected" }),
  ]);
  const client = new AuthClient("/api/v1");
  await assert.rejects(client.logout(), (e) => e instanceof ApiError && e.status === 403);
  assert.equal(calls.length, 2);
  await assert.rejects(client.logout(), /Unexpected sign-out response/);
});

test("username login sends the username without an email or assigned role", async (t) => {
  const calls = fake(t, [
    json({ csrf_token: csrf }),
    json({ user: { id: "employee" }, csrf_token: rotated }),
  ]);
  const client = new AuthClient("/api/v1");
  await client.login("arun.kumar", "fictional fixture password");
  assert.deepEqual(JSON.parse(calls[1].options.body), {
    username: "arun.kumar",
    password: "fictional fixture password",
  });
});
