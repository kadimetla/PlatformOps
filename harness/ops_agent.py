"""The ops agent: routes a conversation to a sub-agent and keeps it there.

The ops agent never acts. It picks a sub-agent from a code registry, either
from an explicit capability the user chose or, with no choice, from the
existing intake classification, and then hands the conversation over. Once a
conversation is bound to a sub-agent, later messages go straight to it with no
routing call. A selection is a choice and not authority: the tenant gate runs
before every start, and again before every resume, so an answer never runs
under policy that was only true when the question was asked.

Boundaries kept from the harness this replaced (harness/core.py is now a thin
facade over this module):
  - one pending question per conversation, answerable once;
  - one run or answer at a time per conversation, so an overlapping request
    cannot replace the pending question of the one still running;
  - an answer must carry the interrupt id of the question and come from the
    actor who started the conversation;
  - the clarification round cap;
  - a refused answer does not consume the pending question.

Not built yet, and not claimed: the viewer-specific capability projection
(build-capability-picker tasks 1.x-2.x) and a durable store (task 4.1).
State lives in this process and has no expiry. So does the run claim: several
workers need the durable store's lease (build-ops-agent 2.7 and 2.10).
"""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from uuid import uuid4

from gateway.auth.schemas import ActorRef
from gateway.auth.sessions import ActorSession
from gateway.dispatcher import KNOWN_WORKSPACES, ROUTE_REGISTRY, check_tenant_policy
from gateway.schemas import (
    IntakeDecision,
    IntakeRequest,
    Intent,
    ScopeHint,
)
from interaction.events import (
    EventKind,
    HITLEvent,
    HITLEventKind,
    HITLStatus,
    PlatformOpsEvent,
)
from workflows.intake.graph import intake_request
from workflows.provision.schemas import ProvisionDraft, ProvisionInvocation

_MAX_CLARIFICATION_ROUNDS = 2  # docs/INTAKE_HITL_ROUTING.md's caller-side cap
_TENANT_REFUSAL = "tenant not authorized for this route"


@dataclass
class AgentTurn:
    """What a sub-agent hands back. `state` is the sub-agent's own opaque
    resume state, set only when the turn ends in a question."""

    event: HITLEvent | PlatformOpsEvent
    state: Any = None


class SubAgent(Protocol):
    agent_id: str
    intent: Intent
    route_id: str
    mutation_requested: bool

    async def start(
        self,
        actor: ActorSession,
        conversation_id: str,
        text: str,
        scope_hint: ScopeHint,
        model: Any,
    ) -> AgentTurn: ...

    def check_resumable(self, state: Any) -> None: ...

    async def resume(
        self,
        actor: ActorSession,
        conversation_id: str,
        state: Any,
        answer: str,
        model: Any,
    ) -> AgentTurn: ...


@dataclass
class _Pending:
    """`pending_kind` is the sub-agent's id, or "intake" while the router
    itself is asking which workflow was meant."""

    pending_kind: str
    interrupt_id: str
    actor_id: str
    scope_hint: ScopeHint | None
    state: Any


@dataclass
class _Bound:
    actor_id: str
    agent_id: str


class ProvisionSubAgent:
    agent_id = "provision"
    intent = Intent.PROVISION
    route_id = "provision"
    mutation_requested = True

    async def start(self, actor, conversation_id, text, scope_hint, model) -> AgentTurn:
        invocation = ProvisionInvocation(raw_text=text, scope_hint=scope_hint)
        return await self._run(actor, conversation_id, invocation, model, round_=0)

    def check_resumable(self, state: tuple[ProvisionInvocation, int]) -> None:
        _, round_ = state
        if round_ + 1 >= _MAX_CLARIFICATION_ROUNDS:
            raise ValueError(
                f"clarification round cap ({_MAX_CLARIFICATION_ROUNDS}) already reached"
            )

    async def resume(self, actor, conversation_id, state, answer, model) -> AgentTurn:
        prior, round_ = state
        invocation = ProvisionInvocation(
            raw_text=f"{prior.raw_text}\n\nClarification: {answer}",
            scope_hint=prior.scope_hint,
        )
        return await self._run(actor, conversation_id, invocation, model, round_=round_ + 1)

    async def _run(self, actor, conversation_id, invocation, model, *, round_) -> AgentTurn:
        handler = ROUTE_REGISTRY["provision"]
        draft: ProvisionDraft = await handler(
            invocation, model, KNOWN_WORKSPACES, actor.actor.execution_grants
        )
        now = datetime.now(timezone.utc)

        if draft.clarification_questions:
            return AgentTurn(
                event=_clarification_event(
                    actor, conversation_id, IntakeDecision(clarification_questions=draft.clarification_questions), now
                ),
                state=(invocation, round_),
            )

        if draft.unavailable_reason is not None:
            return AgentTurn(
                event=_route_event(
                    conversation_id,
                    now,
                    {
                        "intent": "provision",
                        "route": "provision",
                        "ready_to_route": False,
                        "mutation_requested": True,
                        "approval_required": False,
                        "unsupported_reason": draft.unavailable_reason,
                    },
                )
            )

        return AgentTurn(
            event=_route_event(
                conversation_id,
                now,
                {
                    "intent": "provision",
                    "route": "provision",
                    "ready_to_route": True,
                    "mutation_requested": True,
                    "approval_required": False,
                    "profile_id": draft.profile_id,
                    "scope": draft.scope.model_dump() if draft.scope else None,
                    "application_request": (
                        draft.application_request.model_dump()
                        if draft.application_request
                        else None
                    ),
                },
            )
        )


# Capability IDs the client may select -> sub-agent id. A code registry, never
# read from a file or a request. The reviewed catalog that will own these IDs
# is build-capability-picker; until it lands this is the single entry.
_DEFAULT_CAPABILITIES: dict[str, str] = {"provision.static-site": "provision"}


class OpsAgent:
    def __init__(
        self,
        model: Any,
        *,
        extra_agents: Mapping[str, SubAgent] | None = None,
        extra_capabilities: Mapping[str, str] | None = None,
    ):
        self._model = model
        self._agents: dict[str, SubAgent] = {"provision": ProvisionSubAgent()}
        self._agents.update(extra_agents or {})
        self._by_route = {agent.route_id: agent for agent in self._agents.values()}
        self._capabilities = dict(_DEFAULT_CAPABILITIES)
        self._capabilities.update(extra_capabilities or {})
        self.pending: dict[str, _Pending] = {}
        self._bound: dict[str, _Bound] = {}
        self._running: set[str] = set()

    @contextmanager
    def claim(self, conversation_id: str):
        """Hold the conversation for one run or answer; refuse a second one.
        Released however the block ends, cancellation included."""
        if conversation_id in self._running:
            raise ValueError(
                f"conversation {conversation_id!r} is already being processed; "
                "wait for the reply"
            )
        self._running.add(conversation_id)
        try:
            yield
        finally:
            self._running.discard(conversation_id)

    async def handle(
        self,
        actor: ActorSession,
        conversation_id: str,
        text: str,
        scope_hint: ScopeHint | None = None,
        capability_id: str | None = None,
    ) -> HITLEvent | PlatformOpsEvent:
        _require_active_session(actor)
        with self.claim(conversation_id):
            if conversation_id in self.pending:
                raise ValueError(
                    f"a question is already pending for conversation {conversation_id!r}; "
                    "answer it or start a new conversation"
                )
            self.check_owner(conversation_id, actor)
            bound = self._bound.get(conversation_id)

            if capability_id is not None:
                agent_id = self._capabilities.get(capability_id)
                if agent_id is None:
                    raise ValueError(f"unknown capability {capability_id!r}")
                if bound is not None and bound.agent_id != agent_id:
                    raise ValueError(
                        "this conversation is bound to another flow; start a new conversation"
                    )
                return await self._start_agent(actor, conversation_id, self._agents[agent_id], text, scope_hint)

            if bound is not None:
                return await self._start_agent(
                    actor, conversation_id, self._agents[bound.agent_id], text, scope_hint
                )
            return await self._classify(
                actor, conversation_id, IntakeRequest(raw_text=text), scope_hint
            )

    def check_owner(self, conversation_id: str, actor: ActorSession) -> None:
        bound = self._bound.get(conversation_id)
        if bound is not None and bound.actor_id != actor.actor.user_id:
            raise ValueError("conversation belongs to another actor")

    def sub_agent(self, agent_id: str) -> SubAgent:
        return self._agents[agent_id]

    def record_turn(
        self,
        conversation_id: str,
        actor: ActorSession,
        agent: SubAgent,
        scope_hint: ScopeHint | None,
        turn: AgentTurn,
    ) -> HITLEvent | PlatformOpsEvent:
        """Bind the conversation and keep a question pending, as the router does."""
        return self._record(conversation_id, actor, agent, scope_hint, turn)

    async def answer(
        self, actor: ActorSession, conversation_id: str, interrupt_id: str, answer: str
    ) -> HITLEvent | PlatformOpsEvent:
        _require_active_session(actor)
        with self.claim(conversation_id):
            pending = self.pending.get(conversation_id)
            if pending is None:
                raise ValueError(f"no pending clarification for request {conversation_id!r}")
            # Every refusal below happens before the pending entry is popped, so
            # a refused answer leaves the question answerable.
            if pending.interrupt_id != interrupt_id:
                raise ValueError(
                    f"interrupt {interrupt_id!r} does not match the pending "
                    f"clarification for request {conversation_id!r}"
                )
            if pending.actor_id != actor.actor.user_id:
                raise ValueError("resume actor does not match the actor who started this run")
            if not answer:
                raise ValueError("clarification answer must not be empty")

            if pending.pending_kind == "intake":
                prior: IntakeRequest = pending.state
                if prior.clarification_round + 1 >= _MAX_CLARIFICATION_ROUNDS:
                    raise ValueError(
                        f"clarification round cap ({_MAX_CLARIFICATION_ROUNDS}) already reached"
                    )
                self.pending.pop(conversation_id)
                request = IntakeRequest(
                    raw_text=f"{prior.raw_text}\n\nClarification: {answer}",
                    clarification_round=prior.clarification_round + 1,
                )
                return await self._classify(actor, conversation_id, request, pending.scope_hint)

            agent = self._agents[pending.pending_kind]
            # Live re-check: the scope hint stored with the question is not proof
            # of authority now.
            if pending.scope_hint is None or not check_tenant_policy(
                pending.scope_hint.tenant.org_bu, agent.intent
            ):
                raise ValueError(_TENANT_REFUSAL)
            agent.check_resumable(pending.state)
            self.pending.pop(conversation_id)
            turn = await agent.resume(
                actor, conversation_id, pending.state, answer, self._model
            )
            return self._record(conversation_id, actor, agent, pending.scope_hint, turn)

    async def _classify(
        self,
        actor: ActorSession,
        conversation_id: str,
        request: IntakeRequest,
        scope_hint: ScopeHint | None,
    ) -> HITLEvent | PlatformOpsEvent:
        decision = await intake_request(request, self._model)
        now = datetime.now(timezone.utc)

        if decision.clarification_questions:
            event = _clarification_event(actor, conversation_id, decision, now)
            self.pending[conversation_id] = _Pending(
                pending_kind="intake",
                interrupt_id=event.event_id,
                actor_id=actor.actor.user_id,
                scope_hint=scope_hint,
                state=request,
            )
            return event

        agent = self._by_route.get(decision.route) if decision.route else None
        if agent is None:
            # No sub-agent for this route (compliance_check today): report the
            # resolved decision exactly as before, with nothing invoked.
            return _route_event(conversation_id, now, _decision_payload(decision))
        return await self._start_agent(actor, conversation_id, agent, request.raw_text, scope_hint)

    async def _start_agent(
        self,
        actor: ActorSession,
        conversation_id: str,
        agent: SubAgent,
        text: str,
        scope_hint: ScopeHint | None,
    ) -> HITLEvent | PlatformOpsEvent:
        if not tenant_allows(agent, scope_hint):
            return tenant_refusal_event(conversation_id, agent)
        turn = await agent.start(actor, conversation_id, text, scope_hint, self._model)
        return self._record(conversation_id, actor, agent, scope_hint, turn)

    def _record(
        self,
        conversation_id: str,
        actor: ActorSession,
        agent: SubAgent,
        scope_hint: ScopeHint | None,
        turn: AgentTurn,
    ) -> HITLEvent | PlatformOpsEvent:
        self._bound[conversation_id] = _Bound(actor.actor.user_id, agent.agent_id)
        if turn.state is not None:
            self.pending[conversation_id] = _Pending(
                pending_kind=agent.agent_id,
                interrupt_id=turn.event.event_id,
                actor_id=actor.actor.user_id,
                scope_hint=scope_hint,
                state=turn.state,
            )
        return turn.event


def tenant_allows(agent: SubAgent, scope_hint: ScopeHint | None) -> bool:
    """The tenant gate before a sub-agent starts. Shared by the router and by
    registry tools, so a tool cannot start a sub-agent the router would refuse."""
    return scope_hint is not None and check_tenant_policy(
        scope_hint.tenant.org_bu, agent.intent
    )


def tenant_refusal_event(conversation_id: str, agent: SubAgent) -> PlatformOpsEvent:
    return _route_event(
        conversation_id,
        datetime.now(timezone.utc),
        _decision_payload(
            IntakeDecision(
                intent=agent.intent,
                route=agent.route_id,
                ready_to_route=False,
                mutation_requested=agent.mutation_requested,
                unsupported_reason=_TENANT_REFUSAL,
            )
        ),
    )


def _clarification_event(
    actor: ActorSession, conversation_id: str, decision: IntakeDecision, now: datetime
) -> HITLEvent:
    return HITLEvent(
        event_id=str(uuid4()),
        request_id=conversation_id,
        kind=HITLEventKind.CLARIFICATION_REQUIRED,
        status=HITLStatus.PENDING,
        actor=ActorRef(user_id=actor.actor.user_id, email=actor.actor.email),
        payload=decision,
        resume_mode="reinvoke",
        created_at=now,
    )


def _route_event(conversation_id: str, now: datetime, payload: dict) -> PlatformOpsEvent:
    return PlatformOpsEvent(
        event_id=str(uuid4()),
        request_id=conversation_id,
        kind=EventKind.ROUTE_RESOLVED,
        payload=payload,
        created_at=now,
    )


def _decision_payload(decision: IntakeDecision) -> dict:
    return {
        "intent": decision.intent.value if decision.intent else None,
        "route": decision.route,
        "ready_to_route": decision.ready_to_route,
        "mutation_requested": decision.mutation_requested,
        "approval_required": decision.approval_required,
        "unsupported_reason": decision.unsupported_reason,
    }


def _require_active_session(actor: ActorSession) -> None:
    if actor.is_expired:
        raise ValueError(f"session {actor.session_id!r} is expired")
