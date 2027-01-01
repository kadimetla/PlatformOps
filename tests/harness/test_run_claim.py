"""One run or answer at a time per conversation, in one process.

Two overlapping requests could both pass the pending-question check while the
model was being awaited, and the second question replaced the first. A
conversation is now claimed for the length of a run or an answer, in both modes,
and released however it ends. Across processes this needs the durable store's
lease (build-ops-agent 2.7 and 2.10), which is not built.
"""
import asyncio

import pytest
from langchain_core.messages import AIMessage

from harness.core import PlatformOpsHarness
from tests.harness.test_core import (
    _DirectFake, _INVOICES_DEV_HINT, _invoices_dev_grant, _session,
)
from tests.harness.test_ops_agent import _COMPLETE_PROVISION, _MISSING_HOSTNAME

MODES = pytest.mark.parametrize("agent_mode", [False, True], ids=["router", "agent"])
ANSWER = "invoices.dev.example.com"


class _Gated(_DirectFake):
    """A scripted model that, once shut, holds only the next call until the gate
    is set. Later calls pass, so a request that should have been refused fails
    the test instead of hanging it."""

    def __init__(self, *responses):
        super().__init__(*responses)
        self.open = True
        self.fail = None
        self.entered = None

    def shut(self):
        self.open = False
        self.entered = asyncio.Event()
        self.gate = asyncio.Event()

    async def ainvoke(self, messages):
        if not self.open:
            self.open = True
            self.entered.set()
            await self.gate.wait()
        if self.fail is not None:
            error, self.fail = self.fail, None
            raise error
        return await super().ainvoke(messages)


def _script(agent_mode, *workflows):
    """The model's replies for runs that each end as `workflows` says."""
    replies = []
    for workflow in workflows:
        if agent_mode:
            call = AIMessage(content="", tool_calls=[
                {"name": "provision", "args": {"request": "deploy"}, "id": "p1"}])
            replies += [call, *workflow, AIMessage(content="ok")]
        else:
            replies += list(workflow)
    return replies


def _alice():
    return _session(execution_grants=[_invoices_dev_grant()])


def _start(harness, actor, conversation="c1"):
    return harness.start_run(
        actor, conversation, "deploy invoices",
        scope_hint=_INVOICES_DEV_HINT,
        capability_id="provision.static-site",
    )


@MODES
def test_a_second_message_during_a_run_is_refused_and_the_first_question_stays(agent_mode):
    async def scenario():
        model = _Gated(*_script(agent_mode, _MISSING_HOSTNAME))
        harness = PlatformOpsHarness(model, agent_mode=agent_mode)
        alice = _alice()
        model.shut()
        first = asyncio.create_task(_start(harness, alice))
        await model.entered.wait()

        with pytest.raises(ValueError, match="already being processed"):
            await _start(harness, alice)

        model.gate.set()
        question = await first
        assert harness._pending_intake["c1"].interrupt_id == question.event_id

    asyncio.run(scenario())


@MODES
def test_a_message_or_answer_during_a_resume_is_refused(agent_mode):
    async def scenario():
        replies = _script(agent_mode, _MISSING_HOSTNAME) + list(_COMPLETE_PROVISION)
        model = _Gated(*replies)
        harness = PlatformOpsHarness(model, agent_mode=agent_mode)
        alice = _alice()
        question = await _start(harness, alice)
        model.shut()
        resume = asyncio.create_task(
            harness.resume_clarification(alice, "c1", question.event_id, ANSWER)
        )
        await model.entered.wait()

        with pytest.raises(ValueError, match="already being processed"):
            await _start(harness, alice)
        with pytest.raises(ValueError, match="already being processed"):
            await harness.resume_clarification(alice, "c1", question.event_id, ANSWER)

        model.gate.set()
        assert (await resume).payload["ready_to_route"] is True

    asyncio.run(scenario())


@MODES
def test_another_conversation_is_not_held_up(agent_mode):
    async def scenario():
        model = _Gated(*_script(agent_mode, _COMPLETE_PROVISION, _COMPLETE_PROVISION))
        harness = PlatformOpsHarness(model, agent_mode=agent_mode)
        alice = _alice()
        model.shut()
        first = asyncio.create_task(_start(harness, alice, "c1"))
        await model.entered.wait()
        other = await _start(harness, alice, "c2")

        assert other.payload["ready_to_route"] is True
        first.cancel()

    asyncio.run(scenario())


@MODES
def test_a_cancelled_run_releases_the_conversation(agent_mode):
    async def scenario():
        model = _Gated(*_script(agent_mode, _COMPLETE_PROVISION))
        harness = PlatformOpsHarness(model, agent_mode=agent_mode)
        alice = _alice()
        model.shut()
        first = asyncio.create_task(_start(harness, alice))
        await model.entered.wait()
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first

        assert (await _start(harness, alice)).payload["ready_to_route"] is True

    asyncio.run(scenario())


@MODES
def test_a_run_that_fails_releases_the_conversation(agent_mode):
    async def scenario():
        model = _Gated(*_script(agent_mode, _COMPLETE_PROVISION))
        harness = PlatformOpsHarness(model, agent_mode=agent_mode)
        alice = _alice()
        model.fail = RuntimeError("boom")
        # The router lets the error out; agent mode turns it into a message.
        if agent_mode:
            await _start(harness, alice)
        else:
            with pytest.raises(RuntimeError):
                await _start(harness, alice)

        assert (await _start(harness, alice)).payload["ready_to_route"] is True

    asyncio.run(scenario())


def test_a_refused_answer_releases_the_conversation():
    async def scenario():
        model = _Gated(*_script(False, _MISSING_HOSTNAME), *_COMPLETE_PROVISION)
        harness = PlatformOpsHarness(model)
        alice = _alice()
        question = await _start(harness, alice)

        with pytest.raises(ValueError, match="does not match"):
            await harness.resume_clarification(alice, "c1", "wrong", ANSWER)

        outcome = await harness.resume_clarification(alice, "c1", question.event_id, ANSWER)
        assert outcome.payload["ready_to_route"] is True

    asyncio.run(scenario())
