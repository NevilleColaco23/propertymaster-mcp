import logging

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

PATH = "/api/v1/Rooms/availability"
ARGS = {"property_id": 1, "check_in": "2030-01-10", "check_out": "2030-01-12"}


def api_room(**overrides):
    room = {"roomCode": "101", "roomName": "Sea View", "roomType": "Double", "capacity": 2, "pricePerNight": 120.5}
    return {**room, **overrides}


async def call(server, **overrides):
    return await server.call_tool("check_availability", {**ARGS, **overrides})


async def test_happy_path_returns_free_rooms(server, api):
    api.get(PATH).respond(200, json=[api_room(), api_room(roomCode="102", roomName="Garden", roomType=None, capacity=None, pricePerNight=None)])

    data = (await call(server)).structured_content

    assert data["property_id"] == 1
    assert data["check_in"] == "2030-01-10"
    assert data["check_out"] == "2030-01-12"
    assert data["nights"] == 2
    assert data["available_count"] == 2
    assert data["rooms"][0] == {"code": "101", "name": "Sea View", "type": "Double", "capacity": 2, "price_per_night": 120.5}
    assert data["rooms"][1]["type"] is None  # optional room fields may be missing in the data


async def test_empty_result_means_nothing_is_free(server, api):
    api.get(PATH).respond(200, json=[])
    data = (await call(server)).structured_content
    assert data["available_count"] == 0
    assert data["rooms"] == []


async def test_query_params_and_auth_header(server, api, token):
    route = api.get(PATH).respond(200, json=[])

    await call(server, property_id=-1)  # negative ids are real: the demo property

    request = route.calls.last.request
    assert request.url.params.multi_items() == [("propertyId", "-1"), ("checkIn", "2030-01-10"), ("checkOut", "2030-01-12")]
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


async def test_403_with_the_api_json_body_still_gives_the_fixed_message(server, api):
    api.get(PATH).respond(403, json={"message": "You do not have access to this property."})
    with pytest.raises(ToolError) as exc:
        await call(server, property_id=99)
    assert str(exc.value).endswith("No access to that property")


async def test_400_passes_the_api_message(server, api):
    api.get(PATH).respond(400, text="A stay can be at most 60 nights")
    with pytest.raises(ToolError, match="A stay can be at most 60 nights"):
        await call(server)


async def test_404_passes_the_api_message(server, api):
    api.get(PATH).respond(404, json={"message": "Not found"})
    with pytest.raises(ToolError, match="Not found"):
        await call(server)


async def test_timeout_is_reported_as_unavailable(server, api):
    route = api.get(PATH).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ToolError, match="PropertyMaster API unavailable, try again"):
        await call(server)
    assert route.call_count == 2


async def test_unexpected_payload_shapes_are_readable_errors(server, api):
    api.get(PATH).respond(200, json={"rooms": []})
    with pytest.raises(ToolError, match="unexpected response"):
        await call(server)

    api.get(PATH).respond(200, json=[{"roomName": "no code"}])
    with pytest.raises(ToolError, match="unexpected response"):
        await call(server)


# ---- input validation: nothing may be sent when the input is bad ------------------------------


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"property_id": 0}, "property_id is required"),
        ({"check_in": "10/01/2030"}, "check_in must be a date in YYYY-MM-DD"),
        ({"check_out": "20300112"}, "check_out must be a date in YYYY-MM-DD"),
        ({"check_in": "2030-02-30"}, "check_in must be a date"),
        ({"check_in": ""}, "check_in must be a date"),
        ({"check_in": "2030-01-12", "check_out": "2030-01-10"}, "check_out must be after check_in"),
        ({"check_in": "2030-01-10", "check_out": "2030-01-10"}, "check_out must be after check_in"),
        ({"check_in": "2030-01-01", "check_out": "2030-06-01"}, "at most 60 nights"),
    ],
)
async def test_invalid_input_is_rejected_before_any_http_call(server, api, overrides, message):
    route = api.get(PATH).respond(200, json=[])

    with pytest.raises(ToolError, match=message):
        await call(server, **overrides)

    assert route.call_count == 0


async def test_exactly_60_nights_is_allowed(server, api):
    api.get(PATH).respond(200, json=[])
    data = (await call(server, check_in="2030-01-01", check_out="2030-03-02")).structured_content
    assert data["nights"] == 60


async def test_missing_required_arguments_are_rejected_by_the_schema(server, api):
    route = api.get(PATH).respond(200, json=[])
    with pytest.raises(ToolError):
        await server.call_tool("check_availability", {"property_id": 1})
    assert route.call_count == 0


# ---- token safety and metadata -----------------------------------------------------------------


async def test_token_never_appears_in_output_or_logs(server, api, token, caplog):
    caplog.set_level(logging.DEBUG)
    api.get(PATH).respond(200, json=[api_room()])
    ok = await call(server)

    api.get(PATH).respond(400, text=f"bad Bearer {token}")
    with pytest.raises(ToolError) as exc:
        await call(server)

    assert token not in repr(ok)
    assert token not in str(exc.value)
    assert token not in caplog.text


async def test_tool_is_read_only_and_documents_the_checkout_day(server):
    tool = next(t for t in await server.list_tools() if t.name == "check_availability")
    assert tool.annotations.read_only_hint is True
    assert "not a night" in tool.description
