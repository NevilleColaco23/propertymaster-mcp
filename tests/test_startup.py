"""main() is the real entry point: it must refuse to start without a token, and start the server with one."""

import pytest

from propertymaster_mcp import server as server_module


def _clean_env(monkeypatch):
    # setenv then delenv makes monkeypatch remember "was absent" and undo whatever load_dotenv sets
    for name in ("PROPERTYMASTER_API_TOKEN", "PROPERTYMASTER_BASE_URL"):
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)


def test_main_exits_with_code_1_and_a_readable_message_when_the_token_is_missing(tmp_path, monkeypatch, capsys):
    _clean_env(monkeypatch)
    monkeypatch.chdir(tmp_path)  # no .env here either
    built = []
    monkeypatch.setattr(server_module, "build_server", lambda *a, **k: built.append(1))

    with pytest.raises(SystemExit) as exit_info:
        server_module.main()

    captured = capsys.readouterr()
    assert exit_info.value.code == 1
    assert "PROPERTYMASTER_API_TOKEN is not set" in captured.err
    assert captured.out == ""  # stdout is reserved for the MCP protocol
    assert built == []  # the server was never built


def test_main_runs_the_server_when_the_token_is_set(tmp_path, monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PROPERTYMASTER_API_TOKEN", "fake-test-token-not-a-real-jwt")

    class FakeServer:
        ran = False

        def run(self):
            FakeServer.ran = True

    monkeypatch.setattr(server_module, "build_server", lambda settings: FakeServer())

    server_module.main()

    assert FakeServer.ran is True
