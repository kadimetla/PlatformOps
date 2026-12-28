// Run: node --test tests/confirmation.test.mjs   (Node >=22.18 strips TS types natively)
// The login page reads the verification token from the URL fragment, removes
// the fragment BEFORE any request, then sends the token only in the bodies of
// two same-origin POSTs. The CSRF proof goes to browserSession's memory only.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { clearCsrfProof, hasCsrfProof, browserFetch } from "../src/lib/browserSession.ts";
import { extractVerificationToken, makeConfirmOnce, runConfirmation } from "../src/lib/confirmation.ts";

const TOKEN = "tok_AbC-123_xyz";
const PROOF = "proof-from-the-server";
afterEach(() => clearCsrfProof());

function page({ hash = `#token=${TOKEN}`, responses } = {}) {
  const events = [];
  const queue = [...(responses ?? [json(200, { valid: true }), json(200, { subject: "usr_1234", csrf_proof: PROOF })])];
  return {
    events,
    location: { hash, pathname: "/login", search: "?next=1" },
    history: { replaceState: (...args) => events.push({ type: "replaceState", args }) },
    fetch: async (input, init) => {
      events.push({ type: "fetch", input, init });
      const next = queue.shift();
      if (next instanceof Error) throw next;
      return next;
    },
  };
}

function json(status, body) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const fetches = (p) => p.events.filter((e) => e.type === "fetch");

test("extracts only a well-formed token fragment", () => {
  assert.equal(extractVerificationToken(`#token=${TOKEN}`), TOKEN);
  for (const bad of ["", "#", "#token=", "#other=abc", `#token=${TOKEN}&x=1`, "#token=a b", "#token=a/b", "#token=a?b",
                     `#token=${"x".repeat(513)}`, `token=${TOKEN}`, `#TOKEN=${TOKEN}`]) {
    assert.equal(extractVerificationToken(bad), null, bad);
  }
});

test("removes the fragment before any request is made", async () => {
  const p = page();

  await runConfirmation(p);

  assert.equal(p.events[0].type, "replaceState");
  assert.deepEqual(p.events[0].args, [null, "", "/login?next=1"]);
  assert.ok(p.events.findIndex((e) => e.type === "fetch") > 0);
});

test("sends the token only in the body of two same-origin POSTs, intent first", async () => {
  const p = page();

  await runConfirmation(p);

  const calls = fetches(p);
  assert.deepEqual(calls.map((c) => c.input), ["/auth/confirmation/intent", "/auth/confirmation/confirm"]);
  for (const { input, init } of calls) {
    assert.ok(!input.includes(TOKEN), "token must not be in the URL");
    assert.equal(init.method, "POST");
    assert.equal(init.credentials, "same-origin");
    assert.equal(init.cache, "no-store");
    assert.deepEqual(JSON.parse(init.body), { token: TOKEN });
    assert.equal(new Headers(init.headers).get("content-type"), "application/json");
  }
});

test("on success the proof goes to browserSession memory and not into the result", async () => {
  const p = page();

  const result = await runConfirmation(p);

  assert.deepEqual(result, { status: "signed-in", subject: "usr_1234" });
  assert.equal(hasCsrfProof(), true);
  assert.ok(!JSON.stringify(result).includes(PROOF));
  let sent;
  const real = globalThis.fetch;
  globalThis.fetch = async (_url, init) => { sent = new Headers(init.headers).get("x-csrf-proof"); return new Response(""); };
  try { await browserFetch("/runs", { method: "POST" }); } finally { globalThis.fetch = real; }
  assert.equal(sent, PROOF);
});

test("an invalid link never reaches the consuming request", async () => {
  const p = page({ responses: [json(200, { valid: false })] });

  const result = await runConfirmation(p);

  assert.deepEqual(result, { status: "failed" });
  assert.equal(fetches(p).length, 1);
  assert.equal(hasCsrfProof(), false);
});

test("a refused confirmation fails generically and sets no proof", async () => {
  const p = page({ responses: [json(200, { valid: true }), json(400, { detail: "confirmation failed" })] });

  assert.deepEqual(await runConfirmation(p), { status: "failed" });
  assert.equal(hasCsrfProof(), false);
});

test("a failure status is never trusted even when its body looks like success", async () => {
  const refusedConfirm = page({ responses: [json(200, { valid: true }), json(400, { subject: "usr_1234", csrf_proof: PROOF })] });
  assert.deepEqual(await runConfirmation(refusedConfirm), { status: "failed" });
  assert.equal(hasCsrfProof(), false);

  const refusedIntent = page({ responses: [json(500, { valid: true })] });
  assert.deepEqual(await runConfirmation(refusedIntent), { status: "failed" });
  assert.equal(fetches(refusedIntent).length, 1, "a refused intent check must not lead to the consuming request");
});

test("a network error fails generically and does not throw", async () => {
  const p = page({ responses: [new Error("offline")] });

  assert.deepEqual(await runConfirmation(p), { status: "failed" });
  assert.equal(hasCsrfProof(), false);
});

test("an unexpected success body sets no proof", async () => {
  const p = page({ responses: [json(200, { valid: true }), json(200, { subject: "usr_1234" })] });

  assert.deepEqual(await runConfirmation(p), { status: "failed" });
  assert.equal(hasCsrfProof(), false);
});

test("without a token it does nothing: no request and the URL is left alone", async () => {
  const p = page({ hash: "" });

  assert.deepEqual(await runConfirmation(p), { status: "no-link" });
  assert.deepEqual(p.events, []);
});

test("a malformed fragment is not echoed or sent anywhere", async () => {
  const p = page({ hash: "#token=bad token!" });

  assert.deepEqual(await runConfirmation(p), { status: "no-link" });
  assert.deepEqual(p.events, []);
});

test("starting twice (React StrictMode) confirms once", async () => {
  const p = page();
  const start = makeConfirmOnce(p);

  const [a, b] = await Promise.all([start(), start()]);

  assert.deepEqual(a, b);
  assert.equal(fetches(p).length, 2, "one intent and one confirm, not two of each");
});

test("neither the token nor the proof is ever logged", async () => {
  const seen = [];
  const methods = ["log", "info", "warn", "error", "debug"];
  const real = Object.fromEntries(methods.map((m) => [m, console[m]]));
  methods.forEach((m) => { console[m] = (...a) => seen.push(a.join(" ")); });
  try {
    await runConfirmation(page());
    await runConfirmation(page({ responses: [json(200, { valid: true }), json(400, {})] }));
  } finally {
    methods.forEach((m) => { console[m] = real[m]; });
  }
  assert.ok(!seen.join("\n").includes(TOKEN) && !seen.join("\n").includes(PROOF));
});
