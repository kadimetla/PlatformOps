// SPIKE ONLY: assistant-ui chat shell over the existing AG-UI /runs endpoint.
// Chat = assistant-ui (react-ag-ui). Workflow UI = A2UI, fed from the SAME
// HttpAgent via agent.subscribe, because the adapter ignores CUSTOM events.
import { useEffect, useMemo, useState } from "react";
import { AssistantRuntimeProvider, ThreadPrimitive, ComposerPrimitive, MessagePrimitive } from "@assistant-ui/react";
import { useAgUiRuntime, useAgUiInterrupts, useAgUiSubmitInterruptResponses } from "@assistant-ui/react-ag-ui";
import { HttpAgent } from "@ag-ui/client";
import { MessageProcessor } from "@a2ui/web_core/v0_9";
import { basicCatalog, A2uiSurface } from "@a2ui/react/v0_9";
import { browserFetch } from "../lib/browserSession";

function useSurfaces(agent: HttpAgent, onAction: (name: string, ctx: unknown) => void) {
  const processor = useMemo(
    () => new MessageProcessor([basicCatalog], (a) => onAction(a.name, a.context)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );
  const [version, setVersion] = useState(0);
  useEffect(() => {
    processor.onSurfaceCreated(() => setVersion((v) => v + 1));
    processor.onSurfaceDeleted(() => setVersion((v) => v + 1));
    const sub = agent.subscribe({
      onCustomEvent: ({ event }) => {
        if (event.name.startsWith("a2ui.")) processor.processMessages([event.value]);
      },
    });
    return () => sub.unsubscribe();
  }, [agent, processor]);
  void version;
  return [...processor.model.surfacesMap.values()];
}

function Inner({ agent }: { agent: HttpAgent }) {
  const interrupts = useAgUiInterrupts();
  const submit = useAgUiSubmitInterruptResponses();
  // A2UI button action name == interrupt id (interaction/a2ui.py), unchanged.
  const surfaces = useSurfaces(agent, (name, ctx) => {
    void submit([{ interruptId: name, status: "resolved", payload: ctx }]);
  });
  const last = surfaces[surfaces.length - 1];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, padding: 16 }}>
      <ThreadPrimitive.Root>
        <ThreadPrimitive.Viewport>
          <ThreadPrimitive.Messages components={{
            UserMessage: () => <MessagePrimitive.Root><MessagePrimitive.Parts /></MessagePrimitive.Root>,
            AssistantMessage: () => <MessagePrimitive.Root><MessagePrimitive.Parts /></MessagePrimitive.Root>,
          }} />
        </ThreadPrimitive.Viewport>
        <ComposerPrimitive.Root>
          <ComposerPrimitive.Input placeholder="Ask PlatformOps…" />
          <ComposerPrimitive.Send>Send</ComposerPrimitive.Send>
        </ComposerPrimitive.Root>
        <p data-testid="interrupts">pending interrupts: {interrupts.length}</p>
      </ThreadPrimitive.Root>
      <div>{last ? <A2uiSurface surface={last} /> : <em>no A2UI surface yet</em>}</div>
    </div>
  );
}

export default function SpikeApp() {
  const agent = useMemo(() => new HttpAgent({ url: (globalThis as any).__RUNS_URL ?? "/runs", threadId: "spike-1", fetch: browserFetch }), []);
  const runtime = useAgUiRuntime({ agent });
  return <AssistantRuntimeProvider runtime={runtime}><Inner agent={agent} /></AssistantRuntimeProvider>;
}
