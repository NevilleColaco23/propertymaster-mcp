import logging

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

PATH = "/api/v1/property/accessible"


def api_property(**overrides):
    """One property as the API sends it, including fields the tool must NOT expose."""
    row = {
        "id": 1,
        "name": "Demo Seaside Hotel",
        "active": True,
        "rooms": [
            {"id": 11, "companyLogoURL": "https://cdn.test/a.png", "roomCode": "101", "roomName": "Sea View", "active": True},
            {"id": 12, "companyLogoURL": "https://cdn.test/a.png", "roomCode": "102", "roomName": "Garden", "active": False},
        ],
        "companyLogoURL": "https://cdn.test/logo.png",
        "propertyCode": "DEMO-1",
        "createdAt": "2030-01-01T00:00:00Z",
        "createdBy": 4242,
        "updatedAt": None,
        "updatedBy": 4343,
        "isDeleted": False,
        "deletedAt": None,
        "deletedBy": None,
    }
    return {**row, **overrides}


def listing(*props):
    return {"pageIndex": 1, "pageSize": 20, "results": list(props)}


async def call(server):
    return await server.call_tool("list_properties", {})


async def test_happy_path_returns_trimmed_properties(server, api):
    api.get(PATH).respond(200, json=listing(api_property(), api_property(id=-1, name="Demo Guest Property", propertyCode="DEMO-G")))

    data = (await call(server)).structured_content

    assert data["count"] == 2
    assert data["properties"][0] == {
        "property_id": 1,
        "name": "Demo Seaside Hotel",
        "property_code": "DEMO-1",
        "active": True,
        "active_room_count": 1,  # only the active room is counted
    }
    assert data["properties"][1]["property_id"] == -1


async def test_user_ids_logos_and_room_details_are_left_out(server, api):
    api.get(PATH).respond(200, json=listing(api_property()))

    everything = repr(await call(server))

    for hidden in ("4242", "4343", "logo.png", "createdBy", "updatedBy", "Sea View", "roomCode"):
        assert hidden not in everything


async def test_deleted_properties_are_skipped(server, api):
    api.get(PATH).respond(200, json=listing(api_property(), api_property(id=2, isDeleted=True)))
    data = (await call(server)).structured_content
    assert [p["property_id"] for p in data["properties"]] == [1]


async def test_property_without_rooms_has_unknown_room_count(server, api):
    api.get(PATH).respond(200, json=listing(api_property(rooms=None)))
    assert (await call(server)).structured_content["properties"][0]["active_room_count"] is None


async def test_empty_result(server, api):
    api.get(PATH).respond(200, json=listing())
    data = (await call(server)).structured_content
    assert data == {"count": 0, "properties": []}


async def test_uses_the_accessible_endpoint_and_sends_no_query_params(server, api, token):
    route = api.get(PATH).respond(200, json=listing())

    await call(server)

    request = route.calls.last.request
    assert str(request.url.params) == ""
    assert request.headers["Authorization"] == f"Bearer {token}"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "Token expired or invalid, issue a new one"),
        (403, "No access to that property"),
        (500, "PropertyMaster API unavailable, try again"),
    ],
)
async def test_http_errors_become_readable_messages(server, api, status, expected):
    api.get(PATH).respond(status, text="internal details that must not leak")
    with pytest.raises(ToolError) as exc:
        await call(server)
    assert expected in str(exc.value)
    assert "internal details" not in str(exc.value)


async def test_400_passes_the_api_message(server, api):
    api.get(PATH).respond(400, json={"error": "Your properties could not be loaded."})
    with pytest.raises(ToolError, match="Your properties could not be loaded."):
        await call(server)


async def test_timeout_is_reported_as_unavailable(server, api):
    route = api.get(PATH).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ToolError, match="PropertyMaster API unavailable, try again"):
        await call(server)
    assert route.call_count == 2


async def test_unexpected_payload_shapes_are_readable_errors(server, api):
    api.get(PATH).respond(200, json={"something": "else"})
    with pytest.raises(ToolError, match="unexpected response"):
        await call(server)

    api.get(PATH).respond(200, json=listing({"name": "no id"}))
    with pytest.raises(ToolError, match="unexpected response"):
        await call(server)


async def test_token_never_appears_in_output_or_logs(server, api, token, caplog):
    caplog.set_level(logging.DEBUG)
    api.get(PATH).respond(200, json=listing(api_property()))
    ok = await call(server)

    api.get(PATH).respond(400, text=f"bad Bearer {token}")
    with pytest.raises(ToolError) as exc:
        await call(server)

    assert token not in repr(ok)
    assert token not in str(exc.value)
    assert token not in caplog.text


async def test_the_admin_wide_property_list_is_never_requested(server, api):
    accessible = api.get(PATH).respond(200, json=listing())
    everything = api.get("/api/v1/property").respond(200, json=listing())

    await call(server)

    assert accessible.call_count == 1
    assert everything.call_count == 0
