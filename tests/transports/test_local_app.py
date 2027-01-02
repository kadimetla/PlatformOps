"""`platformops app`: the window and the shell chat together (a fake window)."""
import threading

import pytest

from transports.local_app import run_window_and_shell


class _Event:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self):
        for handler in self.handlers:
            handler()


class _Window:
    def __init__(self):
        self.destroyed = threading.Event()
        self.events = type("Events", (), {})()
        self.events.closed = _Event()

    def destroy(self):
        self.destroyed.set()
        self.events.closed.fire()


class _Webview:
    """`start` blocks like the real one, until the window is destroyed."""

    def __init__(self, fail=False):
        self.window, self.fail = _Window(), fail

    def create_window(self, title, url, **_):
        return self.window

    def start(self, func, gui=None):
        if self.fail:
            raise RuntimeError("no display")
        func()
        assert self.window.destroyed.wait(5)


def test_leaving_the_shell_chat_closes_the_window():
    webview = _Webview()

    run_window_and_shell(webview, "http://x", lambda: None)

    assert webview.window.destroyed.is_set()


def test_closing_the_window_leaves_the_shell_chat_running(capsys):
    webview, release, done = _Webview(), threading.Event(), []

    def shell():
        webview.window.destroy()  # the person closes the window first
        release.wait(5)
        done.append(True)

    threading.Timer(0.2, release.set).start()
    run_window_and_shell(webview, "http://x", shell)

    assert done == [True] and "continues here" in capsys.readouterr().out


def test_with_no_window_the_shell_chat_runs_alone(capsys):
    done = []

    run_window_and_shell(_Webview(fail=True), "http://x", lambda: done.append(True))

    assert done == [True] and "No window" in capsys.readouterr().out
