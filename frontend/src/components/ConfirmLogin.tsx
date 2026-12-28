import { useEffect, useState } from "react";
import { makeConfirmOnce, type ConfirmationResult } from "../lib/confirmation.ts";

// One confirmation per page load. The memo outlives StrictMode's double effect,
// so the consuming request is made once.
let start: (() => Promise<ConfirmationResult>) | null = null;
function startOnce(): Promise<ConfirmationResult> {
  start ??= makeConfirmOnce({
    location: window.location,
    history: window.history,
    fetch: window.fetch.bind(window),
  });
  return start();
}

const MESSAGES: Record<"pending" | "failed" | "no-link", string> = {
  pending: "Signing you in…",
  failed: "This sign-in link is invalid, expired or already used. Request a new one.",
  "no-link": "Open the sign-in link from your email to continue.",
};

export default function ConfirmLogin({ onSignedIn }: { onSignedIn: () => void }) {
  const [result, setResult] = useState<ConfirmationResult | null>(null);

  useEffect(() => {
    let live = true;
    startOnce().then((outcome) => {
      if (!live) return;
      setResult(outcome);
      if (outcome.status === "signed-in") onSignedIn();
    });
    return () => {
      live = false;
    };
  }, [onSignedIn]);

  const key = result === null || result.status === "signed-in" ? "pending" : result.status;
  return (
    <main role="status" aria-live="polite">
      <p>{MESSAGES[key]}</p>
    </main>
  );
}
