import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import ts from "typescript";

function compile(path) {
  const source = readFileSync(new URL(path, import.meta.url), "utf8");
  return ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
}

const sessionSource = compile("../src/lib/api.ts");
const authSource = compile("../src/features/auth/api.ts");

function browser(fetch) {
  const storage = new Map();
  const localStorage = {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value),
    removeItem: (key) => storage.delete(key),
  };
  let lastRequest = Promise.resolve();
  const navigator = { locks: { request: (_name, callback) => {
    const operation = lastRequest.then(callback);
    lastRequest = operation.catch(() => {});
    return operation;
  } } };

  return {
    openTab() {
      const window = Object.assign(new EventTarget(), { localStorage });
      const sessionExports = {};
      runInNewContext(sessionSource, { window, navigator, Event, fetch, exports: sessionExports });
      const authExports = {};
      runInNewContext(authSource, {
        exports: authExports,
        require: (path) => {
          assert.equal(path, "@/lib/api");
          return sessionExports;
        },
      });
      return { ...sessionExports, ...authExports };
    },
  };
}

function credentials(userId = "mentee", emailVerified = false) {
  const version = emailVerified ? "verified" : "initial";
  return {
    userId,
    email: `${userId}@example.test`,
    fullName: null,
    role: "MENTEE",
    emailVerified,
    accessToken: `${userId}-access-${version}`,
    refreshToken: `${userId}-refresh-${version}`,
  };
}

function signIn(tab, userId) {
  tab.saveSession(tab.sessionFromAuthResponse(credentials(userId)));
}

test("server verification updates the same session and the next protected request uses the new token", async () => {
  let verified = false;
  let refreshes = 0;
  const tab = browser(async (path, options) => {
    if (path === "/api/auth/me") return Response.json({ id: "mentee", emailVerified: verified });
    if (path === "/api/auth/refresh") {
      refreshes += 1;
      if (refreshes === 1) return Response.json({}, { status: 503 });
      return Response.json(credentials("mentee", true));
    }
    assert.equal(path, "/api/payment/wallet/topups");
    assert.equal(options.headers.Authorization, "Bearer mentee-access-verified");
    return Response.json({ status: "SUCCESS" });
  }).openTab();
  signIn(tab);

  await tab.syncEmailVerification("mentee");
  assert.equal(refreshes, 0);
  verified = true;
  await tab.syncEmailVerification("mentee");
  assert.equal(tab.loadSession().user.emailVerified, false);
  assert.equal(tab.loadSession().refreshToken, "mentee-refresh-initial");

  await tab.syncEmailVerification("mentee");
  assert.equal(tab.loadSession().user.emailVerified, true);
  assert.equal((await tab.api("/api/payment/wallet/topups", { method: "POST" })).status, "SUCCESS");
});

test("a verification link for a different user leaves the signed-in account unchanged", async () => {
  const tab = browser(() => assert.fail("the other user's session must not be refreshed")).openTab();
  signIn(tab, "other-account");

  assert.equal(await tab.refreshUnverifiedSession("mentee"), false);
  assert.equal(tab.loadSession().user.userId, "other-account");
  assert.equal(tab.loadSession().user.emailVerified, false);
});

test("a delayed server status for an old account does not refresh the replacement session", async () => {
  let completeCheck;
  const tab = browser((path) => {
    assert.equal(path, "/api/auth/me");
    return new Promise((resolve) => { completeCheck = resolve; });
  }).openTab();
  signIn(tab, "old-account");

  const check = tab.syncEmailVerification("old-account");
  signIn(tab, "new-account");
  completeCheck(Response.json({ id: "old-account", emailVerified: true }));
  await check;
  assert.equal(tab.loadSession().user.userId, "new-account");
  assert.equal(tab.loadSession().user.emailVerified, false);
});

test("two tabs sharing a session rotate its refresh token only once", async () => {
  let refreshes = 0;
  const profile = browser(async (path) => {
    assert.equal(path, "/api/auth/refresh");
    refreshes += 1;
    return Response.json(credentials("mentee", true));
  });
  const first = profile.openTab();
  const second = profile.openTab();
  signIn(first);

  assert.deepEqual(await Promise.all([first.refreshUnverifiedSession("mentee"), second.refreshUnverifiedSession("mentee")]), [true, true]);
  assert.equal(refreshes, 1);
  assert.equal(second.loadSession().accessToken, "mentee-access-verified");
});

test("a completed refresh cannot restore a session after sign-out", async () => {
  let beginRefresh;
  const started = new Promise((resolve) => { beginRefresh = resolve; });
  let completeRefresh;
  const tab = browser(() => new Promise((resolve) => {
    completeRefresh = resolve;
    beginRefresh();
  })).openTab();
  signIn(tab);

  const refresh = tab.refreshUnverifiedSession("mentee");
  await started;
  tab.saveSession(null);
  completeRefresh(Response.json(credentials("mentee", true)));
  assert.equal(await refresh, false);
  assert.equal(tab.loadSession(), null);
});

test("a replacement account can refresh while the old account's refresh is still pending", async () => {
  let beginOldRefresh;
  const oldStarted = new Promise((resolve) => { beginOldRefresh = resolve; });
  let completeOldRefresh;
  const tokens = [];
  const tab = browser((path, options) => {
    assert.equal(path, "/api/auth/refresh");
    const { refreshToken } = JSON.parse(options.body);
    tokens.push(refreshToken);
    if (refreshToken === "old-account-refresh-initial") {
      return new Promise((resolve) => {
        completeOldRefresh = resolve;
        beginOldRefresh();
      });
    }
    return Response.json(credentials("new-account", true));
  }).openTab();
  signIn(tab, "old-account");

  const oldRefresh = tab.refreshUnverifiedSession("old-account");
  await oldStarted;
  signIn(tab, "new-account");
  const newRefresh = tab.refreshUnverifiedSession("new-account");
  completeOldRefresh(Response.json(credentials("old-account", true)));

  assert.equal(await oldRefresh, false);
  assert.equal(await newRefresh, true);
  assert.deepEqual(tokens, ["old-account-refresh-initial", "new-account-refresh-initial"]);
  assert.equal(tab.loadSession().user.userId, "new-account");
  assert.equal(tab.loadSession().user.emailVerified, true);
});

test("an ordinary 401 retries with fresh credentials and clears the session if renewal is rejected", async () => {
  const attempts = [];
  let rejectRefresh = false;
  const tab = browser(async (path, options) => {
    if (path === "/api/auth/refresh") {
      if (rejectRefresh) return Response.json({}, { status: 401 });
      return Response.json(credentials("mentee", true));
    }
    attempts.push(options.headers.Authorization);
    if (rejectRefresh || options.headers.Authorization === "Bearer mentee-access-initial") {
      return Response.json({}, { status: 401 });
    }
    return Response.json({ ok: true });
  }).openTab();
  signIn(tab);

  assert.equal((await tab.api("/api/profile")).ok, true);
  assert.deepEqual(attempts, ["Bearer mentee-access-initial", "Bearer mentee-access-verified"]);
  rejectRefresh = true;
  await assert.rejects(tab.api("/api/profile"), { status: 401 });
  assert.equal(tab.loadSession(), null);
});
