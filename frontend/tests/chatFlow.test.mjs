// Run: node --test tests/chatFlow.test.mjs   (Node >=22.18 strips TS types natively)
// First-slice task 5.1: the real createThreadClient (HttpAgent + A2UI processor +
// browserFetch) driven over a mock transport that replays the recorded gateway
// conversation (tests/transports/fixtures/agent_provision_conversation.json).
// Nothing here talks to a server or a model.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";

globalThis.window = { location: { href: "http://localhost/" } };

const { createThreadClient } = await import("../src/lib/agui.ts");
const { clearCsrfProof, hasCsrfProof } = await import("../src/lib/browserSession.ts");
const { runConfirmation } = await import("../src/lib/confirmation.ts");

const FIXTURE = JSON.parse(
  readFileSync(new URL("../../tests/transports/fixtures/agent_provision_conversation.json", import.meta.url), "utf8"),
);
const step = (name) => FIXTURE.steps.find((s) => s.name === name);
const PROOF = "proof-from-the-server";
const INTERRUPT = "int-1"; // the fixture normalizes the real id to "<id-1>"

const realFetch = globalThis.fetch;
let calls;
let script; // [{ match(url, body) -> bool, respond() -> Response }]
let release; // optional gate that holds a response open

const restore = (value) => JSON.parse(JSON.stringify(value).replaceAll("<id-1>", INTERRUPT));

function sse(events) {
  const body = events.map((e) => `data: ${JSON.stringify(restore(e))}\n\n`).join("");
  return new Response(body, { status: 200, headers: { "content-type": "text/event-stream" } });
}
const json = (status, body) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

beforeEach(() => {
  calls = [];
  script = [];
  release = null;
  globalThis.fetch = async (input, init = {}) => {
    const url = String(input);
    const body = init.body ? JSON.parse(init.body) : null;
    const headers = new Headers(init.headers);
    calls.push({ url, body, headers, credentials: init.credentials });
    if (release) await release;
    const next = script.shift();
    assert.ok(next, `unscripted request to ${url}`);
    return next(url, body);
  };
});
afterEach(() => {
  globalThis.fetch = realFetch;
  clearCsrfProof();
});

async function signIn() {
  script.push(() => json(200, { valid: true }), () => json(200, { subject: "usr_1234", csrf_proof: PROOF }));
  const result = await runConfirmation({
    location: { hash: "#token=tok_AbC-123", pathname: "/login", search: "" },
    history: { replaceState() {} },
    fetch: globalThis.fetch,
  });
  assert.equal(result.status, "signed-in");
  assert.ok(hasCsrfProof());
}

const kinds = (client) => client.getState().turns.map((t) => t.kind);
const SCOPE = "aiq:it/invoices/dev";

test("sign in, ask for a static website, answer the hostname question, see the outcome", async () => {
  await signIn();
  calls.length = 0;
  const client = createThreadClient("/runs", "thread-1");

  script.push(() => sse(step("request").events));
  await client.sendMessage("deploy invoices", SCOPE);

  let state = client.getState();
  assert.deepEqual(kinds(client), ["user_message", "clarification_required"]);
  assert.equal(state.isSubmitting, false);
  const question = state.turns[1];
  assert.ok(question.surfaceId, "the question turn carries its A2UI card");
  assert.ok(state.surfacesById.has(question.surfaceId));
  assert.equal(question.surfaceId, INTERRUPT);

  script.push(() => sse(step("answer").events));
  await client.sendMessage("invoices.dev.example.com", SCOPE);

  state = client.getState();
  assert.deepEqual(kinds(client), ["user_message", "clarification_required", "user_message", "route_resolved"]);
  assert.equal(state.turns[3].text, "Routed to provision");
  assert.equal(state.isSubmitting, false);

  // The wire: two runs, the second a resume of the open interrupt with the typed answer.
  assert.equal(calls.length, 2);
  assert.ok(calls.every((c) => c.url === "/runs" && c.credentials === "same-origin"));
  assert.ok(calls.every((c) => c.headers.get("x-csrf-proof") === PROOF));
  assert.deepEqual(calls[0].body.forwardedProps, { scope: SCOPE });
  assert.equal(calls[0].body.messages.at(-1).content, "deploy invoices");
  assert.deepEqual(calls[1].body.resume, [
    { interruptId: INTERRUPT, payload: { value: "invoices.dev.example.com" }, status: "resolved" },
  ]);
});

test("a second message while a run is in flight is ignored: one active run", async () => {
  await signIn();
  calls.length = 0;
  const client = createThreadClient("/runs", "thread-1");
  let open;
  release = new Promise((resolve) => (open = resolve));
  script.push(() => sse(step("request").events));

  const first = client.sendMessage("deploy invoices", SCOPE);
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(client.getState().isSubmitting, true);
  const second = client.sendMessage("deploy invoices again", SCOPE); // double submit
  open();
  release = null;
  await Promise.all([first, second]);

  assert.equal(calls.length, 1, "the double submit sent nothing");
  assert.deepEqual(kinds(client), ["user_message", "clarification_required"]);
  assert.equal(client.getState().isSubmitting, false);
});

test("a gateway refusal shows as one error turn and the next message still works", async () => {
  await signIn();
  calls.length = 0;
  const client = createThreadClient("/runs", "thread-1");

  // The status is the one the fixture records for the refused repeat (400). The
  // fixture keeps no detail text, so this detail is a stand-in for the server's.
  const refused = step("answer-repeated").status;
  script.push(() => json(refused, { detail: "stand-in refusal detail" }));
  await client.sendMessage("deploy invoices", SCOPE);

  let state = client.getState();
  assert.deepEqual(kinds(client), ["user_message", "error"]);
  assert.equal(state.turns[1].text, "stand-in refusal detail");
  assert.equal(state.isSubmitting, false);

  script.push(() => sse(step("request").events));
  await client.sendMessage("deploy invoices", SCOPE);

  state = client.getState();
  assert.deepEqual(kinds(client), ["user_message", "error", "user_message", "clarification_required"]);
  assert.equal(state.isSubmitting, false);
  assert.equal(calls.length, 2);
});

// First-slice task 5.2: failure messages. The two runs below are recorded from the
// real gateway (tests/transports/fixtures/agent_failure_runs.json); the expired
// session is the gateway's uniform 401.
const FAILURES = JSON.parse(
  readFileSync(new URL("../../tests/transports/fixtures/agent_failure_runs.json", import.meta.url), "utf8"),
);

for (const run of FAILURES.runs) {
  test(`${run.name}: the user sees the gateway's message and the next message works`, async () => {
    await signIn();
    calls.length = 0;
    const client = createThreadClient("/runs", "thread-1");
    const message = run.events.at(-1).result.text;

    script.push(() => sse(run.events));
    await client.sendMessage("deploy invoices", SCOPE);

    let state = client.getState();
    assert.equal(state.turns.at(-1).text, message);
    assert.equal(state.isSubmitting, false);
    assert.equal(state.turns.some((t) => t.kind === "error"), false, "a stopped run is not a client error");

    script.push(() => sse(step("request").events));
    await client.sendMessage("deploy invoices", SCOPE);

    state = client.getState();
    assert.equal(state.turns.at(-1).kind, "clarification_required");
    assert.equal(state.isSubmitting, false);
    assert.equal(calls.length, 2);
  });
}

test("an expired session tells the user to sign in again, and a fresh sign-in makes the next message work", async () => {
  await signIn();
  calls.length = 0;
  const client = createThreadClient("/runs", "thread-1");

  script.push(() => json(401, { detail: "invalid browser session" }));
  await client.sendMessage("deploy invoices", SCOPE);

  let state = client.getState();
  assert.deepEqual(kinds(client), ["user_message", "error"]);
  assert.match(state.turns[1].text, /sign-in link/i);
  assert.doesNotMatch(state.turns[1].text, /invalid browser session/i);
  assert.equal(state.isSubmitting, false);

  clearCsrfProof(); // the page was reloaded or the proof was dropped
  await signIn();
  script.push(() => sse(step("request").events));
  await client.sendMessage("deploy invoices", SCOPE);

  state = client.getState();
  assert.equal(state.turns.at(-1).kind, "clarification_required");
  assert.equal(calls.at(-1).headers.get("x-csrf-proof"), PROOF);
});

test("a run that ends with empty text does not show a blank turn", async () => {
  await signIn();
  const client = createThreadClient("/runs", "thread-1");
  const run = FAILURES.runs[0];
  const events = run.events.map((e) => (e.type === "RUN_FINISHED" ? { ...e, result: { text: "" } } : e));

  script.push(() => sse(events));
  await client.sendMessage("deploy invoices", SCOPE);

  assert.equal(client.getState().turns.at(-1).text, "Result received");
});
