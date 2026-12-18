import logging

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from propertymaster_mcp.client import MSG_FORBIDDEN, MSG_UNAUTHORIZED, MSG_UNAVAILABLE


async def test_sends_bearer_token_and_returns_json(api, client, token):
    route = api.get("/ping").respond(200, json={"ok": True})

    assert await client.get("/ping") == {"ok": True}
    assert route.calls.last.request.headers["Authorization"] == f"Bearer {token}"


async def test_query_params_are_sent_and_none_values_are_dropped(api, client):
    route = api.get("/q").respond(200, json=[])

    await client.get("/q", {"a": 1, "b": None, "ids": [3, 4]})

    assert route.calls.last.request.url.params.multi_items() == [("a", "1"), ("ids", "3"), ("ids", "4")]


async def test_401_message(api, client):
    route = api.get("/x").respond(401)
    with pytest.raises(ToolError, match=MSG_UNAUTHORIZED):
        await client.get("/x")
    assert route.call_count == 1  # 4xx is never retried


async def test_403_message(api, client):
    api.get("/x").respond(403, json={"message": "You do not have access to this property."})
    with pytest.raises(ToolError, match=MSG_FORBIDDEN):
        await client.get("/x")


@pytest.mark.parametrize(
    ("status", "kwargs", "expected"),
    [
        (400, {"text": "propertyId is required"}, "propertyId is required"),
        (400, {"json": {"message": "Bad dates"}}, "Bad dates"),
        (404, {"json": {"error": "Not found here"}}, "Not found here"),
        (400, {"json": {"title": "One or more validation errors occurred."}}, "One or more validation errors occurred."),
        (400, {"content": b""}, "The API rejected the request (HTTP 400)"),
    ],
)
async def test_400_and_404_pass_the_api_message(api, client, status, kwargs, expected):
    api.get("/x").respond(status, **kwargs)
    with pytest.raises(ToolError) as exc:
        await client.get("/x")
    assert str(exc.value) == expected


async def test_api_message_is_truncated(api, client):
    api.get("/x").respond(400, text="a" * 1000)
    with pytest.raises(ToolError) as exc:
        await client.get("/x")
    assert len(str(exc.value)) == 300


async def test_token_is_scrubbed_if_the_api_echoes_it(api, client, token):
    api.get("/x").respond(400, text=f"bad header Bearer {token}")
    with pytest.raises(ToolError) as exc:
        await client.get("/x")
    assert token not in str(exc.value)


async def test_5xx_is_retried_once_then_reported_as_unavailable(api, client):
    route = api.get("/x").respond(500, text="boom: secret stack trace")
    with pytest.raises(ToolError) as exc:
        await client.get("/x")
    assert str(exc.value) == MSG_UNAVAILABLE
    assert route.call_count == 2


async def test_retry_can_succeed(api, client):
    route = api.get("/x").mock(side_effect=[httpx.Response(503), httpx.Response(200, json={"ok": 1})])
    assert await client.get("/x") == {"ok": 1}
    assert route.call_count == 2


async def test_timeout_is_retried_once_then_reported_as_unavailable(api, client):
    route = api.get("/x").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ToolError) as exc:
        await client.get("/x")
    assert str(exc.value) == MSG_UNAVAILABLE
    assert route.call_count == 2


async def test_connection_error_is_reported_as_unavailable(api, client):
    route = api.get("/x").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(ToolError) as exc:
        await client.get("/x")
    assert str(exc.value) == MSG_UNAVAILABLE
    assert route.call_count == 2


async def test_non_json_success_body_is_reported_as_unavailable(api, client):
    api.get("/x").respond(200, text="<html>gateway page</html>")
    with pytest.raises(ToolError, match=MSG_UNAVAILABLE):
        await client.get("/x")


async def test_token_never_appears_in_logs(api, client, token, caplog):
    caplog.set_level(logging.DEBUG)
    api.get("/ok").respond(200, json={})
    api.get("/fail").respond(500)

    await client.get("/ok")
    with pytest.raises(ToolError):
        await client.get("/fail")

    assert token not in caplog.text


async def test_client_exposes_get_only(client):
    for name in ("post", "put", "patch", "delete", "request"):
        assert not hasattr(client, name)


async def test_a_web_page_answer_logs_a_hint_about_the_base_url(api, client, caplog):
    api.get("/x").respond(200, text="<!doctype html><html></html>")
    with pytest.raises(ToolError, match=MSG_UNAVAILABLE):
        await client.get("/x")
    assert "PROPERTYMASTER_BASE_URL" in caplog.text
