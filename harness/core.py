"""PlatformOpsHarness -- the one runtime object every transport calls
into instead of duplicating orchestration logic. Owns session
validation and per-request clarification state; calls workflows;
wraps results as interaction/events.py's event contracts.

Scope, updated as it grows rather than guessed: workflows/intake/graph.py
resolves a route (compliance_check, provision), and gateway/dispatcher.py
(Slice 4) now gates and dispatches "provision" for real --
workflows.provision.graph.prepare_provision_request runs scope resolution,
profile selection, and typed request extraction. compliance_check still
resolves a route with no registered handler and is reported exactly as
before -- see gateway/dispatcher.py's module docstring for why that's a
deliberate boundary, not an oversight. Only the clarification resume path
(resume_mode="reinvoke") is implemented -- approval resume
(resume_mode="checkpoint_resume") needs a real LangGraph checkpointer
behind the provision workflow's plan/apply nodes, which don't exist yet,
so there's no resume_approval here to fake it.

Requires a caller-provided model, same as workflows.intake.graph's
intake_request -- this project has not chosen an LLM provider (see
that module's docstring), and silently picking one here would repeat
the exact mistake that docstring warns against.

Updated 2026-12-24: routing, conversation binding and per-conversation
pending state moved to harness/ops_agent.py (OpsAgent and its sub-agents).
This class keeps the public surface every transport already calls.
"""
from gateway.auth.sessions import ActorSession
from gateway.schemas import ScopeHint
from harness.agent_mode import AgentMode
from harness.ops_agent import OpsAgent
from interaction.events import HITLEvent, PlatformOpsEvent


class PlatformOpsHarness:
    def __init__(self, model, *, agent_mode: bool = False):
        self._ops = OpsAgent(model)
        self._agent = AgentMode(self._ops, model) if agent_mode else None

    @property
    def mode(self) -> str:
        return "agent" if self._agent is not None else "router"

    @property
    def _pending_intake(self):
        return self._ops.pending

    async def start_run(
        self,
        actor: ActorSession,
        request_id: str,
        text: str,
        scope_hint: ScopeHint | None = None,
        capability_id: str | None = None,
    ) -> HITLEvent | PlatformOpsEvent:
        if self._agent is not None:
            # The agent routes by itself; a client-selected capability is ignored.
            return await self._agent.handle(actor, request_id, text, scope_hint=scope_hint)
        return await self._ops.handle(
            actor, request_id, text, scope_hint=scope_hint, capability_id=capability_id
        )

    async def resume_clarification(
        self, actor: ActorSession, request_id: str, interrupt_id: str, answer: str
    ) -> HITLEvent | PlatformOpsEvent:
        return await self._ops.answer(actor, request_id, interrupt_id, answer)
