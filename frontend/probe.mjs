import { createRequire } from "node:module";
const req = createRequire(import.meta.url);
const login = await (await fetch("http://127.0.0.1:8000/spike/login")).json();
const cookieRes = await fetch("http://127.0.0.1:8000/spike/login");
const cookie = cookieRes.headers.get("set-cookie").split(";")[0];
const csrf = (await cookieRes.json()).csrf_proof;
const f = (u, i = {}) => fetch(u, { ...i, headers: { ...Object.fromEntries(new Headers(i.headers)), cookie, origin: "http://localhost:5173", "x-csrf-proof": csrf } });

for (const [label, path] of [["0.0.57", "@ag-ui/client"], ["1.0.5", "./node_modules/@assistant-ui/react-ag-ui/node_modules/@ag-ui/client"]]) {
  const { HttpAgent } = await import(req.resolve(path));
  const agent = new HttpAgent({ url: "http://127.0.0.1:8000/runs", threadId: "t-" + label, fetch: f });
  agent.messages.push({ id: "m1", role: "user", content: "I need an app" });
  const seen = [];
  try {
    await agent.runAgent({}, {
      onEvent: ({ event }) => { seen.push(event.type + (event.name ? ":" + event.name : "")); },
      onCustomEvent: ({ event }) => { seen.push("CUSTOM-cb:" + event.name); },
    });
  } catch (e) { seen.push("ERROR " + e.message); }
  console.log(label, "events:", seen.join(" | "));
  console.log(label, "pendingInterrupts:", JSON.stringify(agent.pendingInterrupts?.map(i => ({ id: i.id, reason: i.reason }))));
  console.log(label, "assistant messages:", agent.messages.filter(m => m.role === "assistant").length);
}
