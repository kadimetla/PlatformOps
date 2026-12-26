"""AGENT_MESSAGE: the ops agent's own text as a run result (first-slice task 2.2)."""
from datetime import datetime, timezone

from interaction.a2ui import platformops_event_to_a2ui_messages
from interaction.agui import platformops_event_to_run_finished, run_result_to_text
from interaction.events import EventKind, PlatformOpsEvent


def _event(text="Hello there."):
    return PlatformOpsEvent(
        event_id="e1", request_id="r1", kind=EventKind.AGENT_MESSAGE,
        payload={"text": text}, created_at=datetime.now(timezone.utc),
    )


def test_the_agents_text_is_the_transcript_line():
    assert run_result_to_text(_event("Hello there.")) == "Hello there."


def test_an_agent_message_renders_no_card():
    assert platformops_event_to_a2ui_messages(_event()) == []


def test_the_run_finishes_successfully():
    finished = platformops_event_to_run_finished(_event(), thread_id="t", run_id="r")

    assert finished["outcome"] == {"type": "success"}
