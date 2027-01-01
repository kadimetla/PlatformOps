"""Agent mode: the LLM-driven ops agent in place of the router.

A new message runs `AgentLoop` with the registry (today only `provision`). The
router's own guards still apply: an active session, one pending question per
conversation, conversation ownership, and, inside the `provision` tool, the
tenant gate. A question, an outcome and the resume state are recorded exactly as
the router records them, so answering a question is the existing path. The
model's own text is shown only when it answered without calling a tool.

Not built here: memory of earlier messages (the loop sees one message), a state
store, and the other tools (build-ops-agent sections 2 and 4).
"""
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from gateway.auth.sessions import ActorSession
from gateway.schemas import ScopeHint
from harness.agent_loop import AgentLoop, LoopSettings
from harness.ops_agent import OpsAgent, _require_active_session
from harness.provision_tool import ProvisionToolRun
from harness.tool_registry import ToolRegistry
from interaction.events import EventKind, HITLEvent, PlatformOpsEvent

_SYSTEM_PROMPT = (
    "You are the PlatformOps ops agent. When the user asks to provision or deploy "
    "infrastructure, call the provision tool with their request. For anything else, "
    "answer briefly and say what you can help with. Never say an action happened "
    "unless a tool reported it."
)


class AgentMode:
    def __init__(self, ops: OpsAgent, model: Any, settings: LoopSettings | None = None):
        self._ops = ops
        self._model = model
        self._settings = settings or LoopSettings()

    async def handle(
        self,
        actor: ActorSession,
        conversation_id: str,
        text: str,
        scope_hint: ScopeHint | None = None,
    ) -> HITLEvent | PlatformOpsEvent:
        _require_active_session(actor)
        with self._ops.claim(conversation_id):
            if conversation_id in self._ops.pending:
                raise ValueError(
                    f"a question is already pending for conversation {conversation_id!r}; "
                    "answer it or start a new conversation"
                )
            self._ops.check_owner(conversation_id, actor)

            provision = self._ops.sub_agent("provision")
            run = ProvisionToolRun(provision, actor, conversation_id, scope_hint, self._model)
            loop = AgentLoop(self._model, ToolRegistry([run.tool()]), settings=self._settings)
            result = await loop.run(_SYSTEM_PROMPT, text)

            # A run a cap or an error stopped commits nothing: whatever the tool
            # proposed is discarded, so no question is left pending and the
            # conversation is not bound to the sub-agent.
            if run.turn is not None and result.stopped is None:
                return self._ops.record_turn(conversation_id, actor, provision, scope_hint, run.turn)
            return PlatformOpsEvent(
                event_id=str(uuid4()),
                request_id=conversation_id,
                kind=EventKind.AGENT_MESSAGE,
                payload={"text": result.text},
                created_at=datetime.now(timezone.utc),
            )
