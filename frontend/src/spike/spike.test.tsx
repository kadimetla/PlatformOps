// @vitest-environment jsdom
globalThis.ResizeObserver = class { observe(){} unobserve(){} disconnect(){} } as any;
Element.prototype.scrollTo = () => {};
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import SpikeApp from "./SpikeApp";
import { setCsrfProof } from "../lib/browserSession";

test("assistant-ui over /runs: message -> interrupt + A2UI surface -> resume", async () => {
  const res = await fetch("http://127.0.0.1:8000/spike/login");
  const cookie = res.headers.get("set-cookie")!.split(";")[0];
  setCsrfProof((await res.json()).csrf_proof);
  const realFetch = globalThis.fetch;
  globalThis.fetch = ((u: any, i: any = {}) =>
    realFetch(u, { ...i, headers: { ...Object.fromEntries(new Headers(i.headers)), cookie, origin: "http://localhost:5173" } })) as any;
  (globalThis as any).__RUNS_URL = "http://127.0.0.1:8000/runs";

  render(<SpikeApp />);
  const input = await screen.findByPlaceholderText("Ask PlatformOps…");
  await userEvent.type(input, "I need an app");
  await userEvent.click(screen.getByText("Send"));

  await waitFor(() => expect(screen.getByTestId("interrupts").textContent).toContain("1"), { timeout: 8000 });
  console.log("INTERRUPT COUNT:", screen.getByTestId("interrupts").textContent);
  await waitFor(() => expect(screen.queryByText("no A2UI surface yet")).toBeNull(), { timeout: 5000 });
  const before = (document.body.innerHTML.match(/data-message-id/g) || []).length;
  await userEvent.click(screen.getByText("provision"));
  await waitFor(() => expect(screen.getByTestId("interrupts").textContent).toBeTruthy(), { timeout: 5000 });
  await new Promise((r) => setTimeout(r, 1500));
  console.log("AFTER CLICK:", screen.getByTestId("interrupts").textContent, "msgs before/after:", before, (document.body.innerHTML.match(/data-message-id/g) || []).length);
}, 20000);
