"""`platformops app`: the local chat in a desktop window and in the shell (a trial).

One process. A thread runs the local server the window shows, the window runs on
the main thread, as pywebview requires, and the terminal chat runs in another
thread of the shell that started it. The two use the same cloud tools and
sign-in but keep separate conversations: showing one conversation in both needs
the server to push messages to the page, which is not built. Closing the window
leaves the shell chat running; `/quit` closes both. With no window available the
shell chat runs alone.
"""
import asyncio
import secrets
import signal
import socket
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from transports.local_chat import LocalAgent, build_local_model, chat
from transports.local_web import _DIST, create_local_app


def run_window_and_shell(webview: Any, url: str, shell: Callable[[], None]) -> None:
    """Show `url` in a window while `shell` runs; return when both have ended."""
    window = webview.create_window("PlatformOps", url, width=1100, height=800)
    closed = threading.Event()
    window.events.closed += closed.set

    def shell_then_close() -> None:
        try:
            shell()
        finally:
            if not closed.is_set():
                window.destroy()

    thread = threading.Thread(target=shell_then_close)
    try:
        # Qt on Linux: installs with the package; the GTK route needs system libraries.
        webview.start(thread.start, gui="qt" if sys.platform.startswith("linux") else None)
    except Exception as error:  # no display or no web engine
        if thread.ident is not None:
            raise
        print(f"No window ({type(error).__name__}); continuing in the shell.")
        shell()
        return
    if thread.is_alive():
        print("Window closed. The chat continues here; type /quit to leave.")
    thread.join()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def run_local_app(cloud_name: str, target: str) -> int:
    import uvicorn

    try:
        import webview
    except ImportError:
        print("The window needs pywebview. Run:  uv sync --extra desktop")
        return 1
    if not (_DIST / "index.html").exists():
        print("The web page is not built. Run:  cd frontend && npm install && npm run build")
        return 1

    model = build_local_model()
    commands: list[str] = []
    window_agent = LocalAgent(cloud_name, target, model=model, on_command=commands.append)
    token, port = secrets.token_urlsafe(32), _free_port()
    server = uvicorn.Server(uvicorn.Config(
        create_local_app(window_agent, token=token, port=port, commands=commands, static_dir=_DIST),
        host="127.0.0.1", port=port, log_level="warning",
    ))
    serving = threading.Thread(target=server.run, daemon=True)
    serving.start()
    while not server.started:
        if not serving.is_alive():
            print("The local server did not start.")
            return 1
        time.sleep(0.05)

    # The window's event loop would swallow Ctrl+C; let it end the program.
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    try:
        run_window_and_shell(
            webview,
            f"http://127.0.0.1:{port}/#local={token}",
            lambda: asyncio.run(chat(cloud_name, target, model=model)),
        )
    finally:
        server.should_exit = True
        serving.join(5)
    return 0
