"""The server reads only the `exp` claim of the token, to warn about expiry. It never verifies or keeps other claims."""

import base64
import json
import logging
import time

import pytest

from propertymaster_mcp import server as server_module
from propertymaster_mcp.config import load_settings, seconds_until_expiry
from propertymaster_mcp.server import EXPIRED_NOTE, build_server


def fake_jwt(**claims) -> str:
    """A structurally valid but unsigned and obviously fake JWT, built at runtime."""

    def part(obj) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    return f"{part({'alg': 'none'})}.{part(claims)}.fake-signature"


def settings_for(token: str):
    return load_settings({"PROPERTYMASTER_API_TOKEN": token})


def test_seconds_until_expiry_for_a_future_and_a_past_token():
    now = 1_000_000.0
    assert seconds_until_expiry(fake_jwt(exp=now + 900), now=now) == 900
    assert seconds_until_expiry(fake_jwt(exp=now - 60), now=now) == -60


def test_uses_the_real_clock_by_default():
    assert 890 < seconds_until_expiry(fake_jwt(exp=time.time() + 900)) <= 900


@pytest.mark.parametrize(
    "token",
    [
        "not-a-jwt",
        "a.b.c",
        "a..c",
        fake_jwt(sub="1"),  # no exp claim
        fake_jwt(exp="soon"),  # exp is not a number
        fake_jwt(exp=True),  # a boolean is not a timestamp
        "a." + base64.urlsafe_b64encode(b"[1, 2]").decode() + ".c",  # payload is not an object
    ],
)
def test_unreadable_tokens_give_none_and_never_raise(token):
    assert seconds_until_expiry(token) is None


def test_expired_token_adds_a_warning_to_the_server_instructions():
    server = build_server(settings_for(fake_jwt(exp=time.time() - 60)))
    assert EXPIRED_NOTE in server.instructions


def test_valid_or_unreadable_token_leaves_the_instructions_alone():
    for token in (fake_jwt(exp=time.time() + 900), "not-a-jwt"):
        assert EXPIRED_NOTE not in build_server(settings_for(token)).instructions


def _run_main(monkeypatch, tmp_path, token: str):
    for name in ("PROPERTYMASTER_API_TOKEN", "PROPERTYMASTER_BASE_URL"):
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PROPERTYMASTER_API_TOKEN", token)

    class FakeServer:
        def run(self):
            pass

    monkeypatch.setattr(server_module, "build_server", lambda settings: FakeServer())
    server_module.main()


def test_startup_warns_when_the_token_has_expired(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    token = fake_jwt(exp=time.time() - 60, email="demo.user@example.test")

    _run_main(monkeypatch, tmp_path, token)

    assert "has EXPIRED" in caplog.text
    assert token not in caplog.text
    assert "demo.user@example.test" not in caplog.text  # other claims are never read or logged


def test_startup_reports_the_minutes_left(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.INFO)

    _run_main(monkeypatch, tmp_path, fake_jwt(exp=time.time() + 14 * 60 + 45))  # 14m45s: clear of the rounding edge

    assert "expires in about 15 minute(s)" in caplog.text


def test_startup_says_nothing_about_expiry_for_a_token_without_exp(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.INFO)

    _run_main(monkeypatch, tmp_path, "not-a-jwt")

    assert "expire" not in caplog.text.lower()
