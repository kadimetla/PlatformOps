"""The model key for the local commands: from the environment, else from the
person's own key file, else asked for once.

The file is outside the repository, readable only by its owner, and uses the
shell form `export OPENAI_API_KEY=...` so it can also be sourced. The key is
typed hidden and never printed. A system secure store should replace the file
before this is packaged for others.
"""
import getpass
import os
import shlex
import sys
from collections.abc import Callable, MutableMapping
from pathlib import Path

KEY_NAME = "OPENAI_API_KEY"
KEY_FILE = Path.home() / ".config" / "platformops" / "llm.env"


def _saved(path: Path) -> str | None:
    try:
        lines = path.read_text().splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    for line in lines:
        name, _, value = line.strip().removeprefix("export ").partition("=")
        if name == KEY_NAME:
            try:
                words = shlex.split(value)
            except ValueError:
                return None
            return words[0] if words else None
    return None


def _save(path: Path, key: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w") as file:
        os.chmod(path, 0o600)  # an existing file keeps its old mode otherwise
        file.write(f"export {KEY_NAME}={shlex.quote(key)}\n")


def load_model_key(
    *,
    environ: MutableMapping[str, str] = os.environ,
    path: Path = KEY_FILE,
    ask: Callable[[str], str] = getpass.getpass,
    interactive: Callable[[], bool] = lambda: sys.stdin.isatty(),
) -> bool:
    """Put the key into `environ`. False when there is none."""
    if environ.get(KEY_NAME):
        return True
    key = _saved(path)
    if key is None and interactive():
        print(f"No model key yet. It will be saved in {path}, readable only by you.")
        try:
            key = ask("OpenAI API key (typing is hidden, Enter to skip): ").strip()
        except (EOFError, KeyboardInterrupt):
            key = ""
        if key:
            _save(path, key)
    if not key:
        return False
    environ[KEY_NAME] = key
    return True
