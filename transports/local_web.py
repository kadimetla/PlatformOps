"""`platformops web`: the local cloud chat in the existing web page.

One process on this machine serves the built frontend and `/runs`, using the
same agent as `platformops chat`. It binds to the loopback address only. Every
run needs the one-time token printed in the link, and a request naming another
host or origin is refused, so another website open in the same browser cannot
use your cloud sign-in through it. No database or PlatformOps sign-in.
"""
import hmac
import secrets
from pathlib import Path
from typing import Any
from uuid import uuid4
from datetime import datetime, timezone

from ag_ui import core as ag_ui
from ag_ui.encoder import EventEncoder
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from interaction.agui import platformops_event_to_run_finished, run_result_to_text
from interaction.events import EventKind, PlatformOpsEvent
from transports.local_chat import LocalAgent, build_local_model

_DIST = Path(__file__).parents[1] / "frontend" / "dist"


def create_local_app(
    agent: LocalAgent,
    *,
    token: str,
    port: int,
    commands: list[str],
    static_dir: Path | None = None,
) -> FastAPI:
    """`commands` collects what the agent runs, so each reply can show it."""
    app = FastAPI()
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    busy: set[str] = set()

    @app.post("/runs")
    async def runs(request: Request) -> StreamingResponse:
        origin = request.headers.get("origin")
        if request.headers.get("host") not in hosts or (
            origin is not None and origin.removeprefix("http://") not in hosts
        ):
            raise HTTPException(status_code=403, detail="this server is for this machine only")
        if not hmac.compare_digest(
            request.headers.get("x-csrf-proof", "").encode(), token.encode()
        ):
            raise HTTPException(status_code=401, detail="open the link printed by `platformops web`")
        try:
            run_input = ag_ui.RunAgentInput.model_validate(await request.json())
        except (ValueError, ValidationError):
            raise HTTPException(status_code=400, detail="invalid run body") from None
        text = next(
            (m.content for m in reversed(run_input.messages) if m.role == "user"), None
        )
        if not isinstance(text, str) or not text.strip():
            raise HTTPException(status_code=400, detail="a message is required")
        thread = run_input.thread_id
        if thread in busy:
            raise HTTPException(status_code=400, detail="still working on your last message")

        busy.add(thread)
        try:
            commands.clear()
            line = text.strip()
            if line.split()[0] == "/login":
                reply, error = "Sign in from the terminal: type /login in `platformops chat`.", None
            elif line.startswith("/"):
                reply, error = await agent.command(thread, line), None
            else:
                reply, error = await agent.ask(thread, line)
            ran = "".join(f"\nran: {command}" for command in commands)
        finally:
            busy.discard(thread)
        if error:
            reply += f" (model error: {error})"
        event = PlatformOpsEvent(
            event_id=str(uuid4()),
            request_id=thread,
            kind=EventKind.AGENT_MESSAGE,
            payload={"text": reply + ("\n" + ran if ran else "")},
            created_at=datetime.now(timezone.utc),
        )
        finished = platformops_event_to_run_finished(
            event, thread_id=thread, run_id=run_input.run_id
        )

        async def stream():
            encoder = EventEncoder()
            message_id = f"{run_input.run_id}-text"
            yield encoder.encode(
                ag_ui.RunStartedEvent(thread_id=thread, run_id=run_input.run_id)
            )
            yield encoder.encode(
                ag_ui.TextMessageStartEvent(message_id=message_id, role="assistant")
            )
            yield encoder.encode(
                ag_ui.TextMessageContentEvent(message_id=message_id, delta=run_result_to_text(event))
            )
            yield encoder.encode(ag_ui.TextMessageEndEvent(message_id=message_id))
            yield encoder.encode(ag_ui.RunFinishedEvent(**finished))

        return StreamingResponse(stream(), media_type="text/event-stream")

    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True))
    return app


def run_local_web(cloud_name: str, target: str, *, port: int) -> int:
    import uvicorn

    if not (_DIST / "index.html").exists():
        print("The web page is not built. Run:  cd frontend && npm install && npm run build")
        return 1
    commands: list[str] = []

    def on_command(command: str) -> None:
        commands.append(command)
        print(f"  > {command}")

    agent = LocalAgent(cloud_name, target, model=build_local_model(), on_command=on_command)
    token = secrets.token_urlsafe(32)
    app = create_local_app(
        agent, token=token, port=port, commands=commands, static_dir=_DIST
    )
    print(f"Read-only {cloud_name} chat. Messages and tool results go to your model provider.")
    print(f"\n  Open:  http://127.0.0.1:{port}/#local={token}\n\nCtrl+C to stop.")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    return 0
