"""The `provision` registry tool: today's ProvisionSubAgent, called by the agent.

The harness binds the actor, conversation, scope hint and model when a run
starts. The model supplies only the request text, so it cannot widen scope or
change identity, and the registry refuses any other argument. The tenant gate is
the router's own (`tenant_allows`) and runs before the sub-agent starts. The
tool proposes: it applies, seals and executes nothing.

The model sees a short typed outcome. The full event and the resume state are
kept on `turn` for the harness, which streams the event to the user and keeps
the question pending, as the router does today.
"""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from gateway.auth.sessions import ActorSession
from gateway.schemas import ScopeHint
from harness.ops_agent import (
    AgentTurn,
    SubAgent,
    tenant_allows,
    tenant_refusal_event,
)
from harness.tool_registry import Authority, Tool
from interaction.events import HITLEvent


class ProvisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: str = Field(min_length=1, description="What the user wants provisioned.")


class ProvisionOutcome(BaseModel):
    kind: Literal["question", "routed", "unavailable"]
    message: str


class ProvisionToolRun:
    def __init__(
        self,
        sub_agent: SubAgent,
        actor: ActorSession,
        conversation_id: str,
        scope_hint: ScopeHint | None,
        model: Any,
    ):
        self._sub_agent = sub_agent
        self._actor = actor
        self._conversation_id = conversation_id
        self._scope_hint = scope_hint
        self._model = model
        self.turn: AgentTurn | None = None

    def tool(self) -> Tool:
        return Tool(
            name="provision",
            description=(
                "Provision reviewed infrastructure for the user's request. Pass only "
                "the request text; the target comes from the user's resolved context."
            ),
            input_model=ProvisionInput,
            output_model=ProvisionOutcome,
            authority=Authority.PROPOSE,
            run=self._run,
        )

    async def _run(self, args: ProvisionInput) -> ProvisionOutcome:
        if not tenant_allows(self._sub_agent, self._scope_hint):
            self.turn = AgentTurn(
                event=tenant_refusal_event(self._conversation_id, self._sub_agent)
            )
            return ProvisionOutcome(
                kind="unavailable", message=self.turn.event.payload["unsupported_reason"]
            )
        self.turn = await self._sub_agent.start(
            self._actor, self._conversation_id, args.request, self._scope_hint, self._model
        )
        event = self.turn.event
        if isinstance(event, HITLEvent):
            return ProvisionOutcome(
                kind="question", message=event.payload.clarification_questions[0].question
            )
        if event.payload.get("ready_to_route"):
            return ProvisionOutcome(kind="routed", message="The request is ready to route.")
        return ProvisionOutcome(
            kind="unavailable",
            message=event.payload.get("unsupported_reason") or "The request cannot be provisioned.",
        )
