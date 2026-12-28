// Passwordless confirmation for the login page (compose-browser-gateway-app
// 3.3). The emailed link carries an opaque token in its URL FRAGMENT, which the
// browser never sends to a server. This module reads it, removes it from the
// address bar BEFORE any request, then sends it only in the bodies of two
// same-origin POSTs (the non-consuming intent check, then the confirmation).
// The CSRF proof from the response goes to browserSession's memory and nowhere
// else: not into the result, storage, the URL or the console. Failures are one
// generic outcome, so the page cannot tell an expired link from a used one.
import { setCsrfProof } from "./browserSession.ts";

const TOKEN_FRAGMENT = /^#token=([A-Za-z0-9_-]{1,512})$/;
const INTENT = "/auth/confirmation/intent";
const CONFIRM = "/auth/confirmation/confirm";

export type ConfirmationResult =
  | { status: "signed-in"; subject: string }
  | { status: "failed" }
  | { status: "no-link" };

export interface ConfirmationPage {
  location: { hash: string; pathname: string; search: string };
  history: { replaceState(data: unknown, unused: string, url?: string | null): void };
  fetch: typeof fetch;
}

export function extractVerificationToken(hash: string): string | null {
  const match = TOKEN_FRAGMENT.exec(hash);
  return match === null ? null : match[1];
}

function post(page: ConfirmationPage, route: string, token: string): Promise<Response> {
  return page.fetch(route, {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token }),
  });
}

export async function runConfirmation(page: ConfirmationPage): Promise<ConfirmationResult> {
  const token = extractVerificationToken(page.location.hash);
  if (token === null) return { status: "no-link" };
  page.history.replaceState(null, "", page.location.pathname + page.location.search);
  try {
    const intent = await post(page, INTENT, token);
    if (!intent.ok || (await intent.json()).valid !== true) return { status: "failed" };
    const confirmed = await post(page, CONFIRM, token);
    if (!confirmed.ok) return { status: "failed" };
    const body = await confirmed.json();
    if (typeof body?.subject !== "string" || typeof body?.csrf_proof !== "string" || body.csrf_proof === "") {
      return { status: "failed" };
    }
    setCsrfProof(body.csrf_proof);
    return { status: "signed-in", subject: body.subject };
  } catch {
    return { status: "failed" };
  }
}

/** One confirmation per page load, so React StrictMode's double effect cannot
 * fire the consuming request twice. */
export function makeConfirmOnce(page: ConfirmationPage): () => Promise<ConfirmationResult> {
  let pending: Promise<ConfirmationResult> | null = null;
  return () => (pending ??= runConfirmation(page));
}
