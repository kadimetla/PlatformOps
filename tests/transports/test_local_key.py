"""Where the local commands get the model key (no real key, no network)."""
import stat

import pytest

from transports.local_key import load_model_key


def _never(_):
    pytest.fail("asked for a key")


def test_a_key_already_in_the_environment_is_used_and_nothing_is_written(tmp_path):
    path, env = tmp_path / "llm.env", {"OPENAI_API_KEY": "from-env"}

    assert load_model_key(environ=env, path=path, ask=_never, interactive=lambda: True)
    assert env["OPENAI_API_KEY"] == "from-env" and not path.exists()


def test_a_typed_key_is_saved_for_its_owner_only_and_read_next_time(tmp_path, capsys):
    path, env = tmp_path / "sub" / "llm.env", {}

    assert load_model_key(environ=env, path=path, ask=lambda _: " sk-a'b ", interactive=lambda: True)
    assert env["OPENAI_API_KEY"] == "sk-a'b"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert "sk-a" not in capsys.readouterr().out

    again = {}
    assert load_model_key(environ=again, path=path, ask=_never, interactive=lambda: True)
    assert again["OPENAI_API_KEY"] == "sk-a'b"


@pytest.mark.parametrize("interactive", [True, False])
def test_with_no_key_nothing_is_saved(tmp_path, interactive):
    path, env = tmp_path / "llm.env", {}
    ask = (lambda _: "") if interactive else _never

    assert not load_model_key(environ=env, path=path, ask=ask, interactive=lambda: interactive)
    assert env == {} and not path.exists()
