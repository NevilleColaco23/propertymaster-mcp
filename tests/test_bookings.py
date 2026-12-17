import logging

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

PATH = "/api/v1/Bookings/GetBookings"


def api_row(**overrides):
    """One booking as the API sends it (camelCase), including fields the tool must NOT expose."""
    row = {
        "_id": "1001",
        "bookingId": "BK-1001",
        "guestId": 555,
        "staffId": 7,
        "roomNumber": "101",
        "bookingDate": "2030-01-02T10:00:00Z",
        "checkInDate": "2030-02-10T00:00:00Z",
        "checkOutDate": "2030-02-12T00:00:00Z",
        "numberOfGuests": 2,
        "totalPrice": 240.5,
        "paymentStatusId": "pay-1",
        "bookingSourceId": "src-1",
        "specialRequests": ["Demo Guest wants a quiet room", "demo.guest@example.test"],
        "isConfirmed": True,
        "status": "confirmed",
        "cancellationReason": "Demo Guest phoned 555-0100",
        "cancelledAt": None,
        "lastModified": "2030-01-02T10:00:00Z",
    }
    return {**row, **overrides}


def page(*rows, total=None):
    return {"pageIndex": 1, "pageSize": 20, "totalRowCount": len(rows) if total is None else total, "results": list(rows)}


async def call(server, **args):
    return await server.call_tool("get_bookings", args)


async def test_happy_path_returns_trimmed_bookings(server, api):
    api.get(PATH).respond(200, json=page(api_row(), api_row(_id="1002", bookingId="BK-1002", roomNumber="102"), total=42))

    result = await call(server)

    data = result.structured_content
    assert data["total_count"] == 42
    assert data["returned"] == 2
    assert data["bookings"][0] == {
        "booking_id": "BK-1001",
        "room": "101",
        "check_in": "2030-02-10",
        "check_out": "2030-02-12",
        "guests": 2,
        "total_price": 240.5,
        "status": "confirmed",
        "confirmed": True,
    }


async def test_guest_and_other_private_data_is_left_out(server, api):
    api.get(PATH).respond(200, json=page(api_row()))

    result = await call(server)

    everything = repr(result)
    for private in ("555", "Demo Guest", "demo.guest@example.test", "555-0100", "guestId", "specialRequests", "cancellationReason"):
        assert private not in everything


async def test_old_booking_without_status_reads_as_confirmed(server, api):
    api.get(PATH).respond(200, json=page(api_row(status=None, isConfirmed=False)))
    booking = (await call(server)).structured_content["bookings"][0]
    assert booking["status"] == "confirmed"
    assert booking["confirmed"] is False


async def test_cancelled_booking_keeps_its_status(server, api):
    api.get(PATH).respond(200, json=page(api_row(status="cancelled")))
    assert (await call(server)).structured_content["bookings"][0]["status"] == "cancelled"


async def test_empty_result(server, api):
    api.get(PATH).respond(200, json=page())

    data = (await call(server)).structured_content

    assert data["bookings"] == []
    assert data["returned"] == 0
    assert data["total_count"] == 0


async def test_default_query_params(server, api):
    route = api.get(PATH).respond(200, json=page())
    await call(server)
    assert route.calls.last.request.url.params.multi_items() == [("PageIndex", "1"), ("PageSize", "20")]


async def test_all_query_params_are_sent(server, api):
    route = api.get(PATH).respond(200, json=page())

    await call(server, start_date="2030-01-01", end_date="2030-01-31", property_ids=[3, -1], page=2, page_size=5)

    assert route.calls.last.request.url.params.multi_items() == [
        ("PageIndex", "2"),
        ("PageSize", "5"),
        ("StartDate", "2030-01-01"),
        ("EndDate", "2030-01-31"),
        ("PropertyIds", "3"),
        ("PropertyIds", "-1"),
    ]


async def test_authorization_header_is_sent(server, api, token):
    route = api.get(PATH).respond(200, json=page())
    await call(server)
    assert route.calls.last.request.headers["Authorization"] == f"Bearer {token}"


async def test_page_size_cuts_the_list(server, api):
    rows = [api_row(_id=str(i), bookingId=f"BK-{i}") for i in range(5)]
    api.get(PATH).respond(200, json=page(*rows, total=5))

    data = (await call(server, page_size=2)).structured_content

    assert data["returned"] == 2
    assert [b["booking_id"] for b in data["bookings"]] == ["BK-0", "BK-1"]
    assert data["total_count"] == 5  # the total still counts every match


# ---- errors -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "Token expired or invalid, issue a new one"),
        (403, "No access to that property"),
        (500, "PropertyMaster API unavailable, try again"),
        (503, "PropertyMaster API unavailable, try again"),
    ],
)
async def test_http_errors_become_readable_messages(server, api, status, expected):
    api.get(PATH).respond(status, text="internal details that must not leak")
    with pytest.raises(ToolError) as exc:
        await call(server)
    assert expected in str(exc.value)
    assert "internal details" not in str(exc.value)


async def test_400_passes_the_api_message(server, api):
    api.get(PATH).respond(400, json={"message": "PageSize is invalid"})
    with pytest.raises(ToolError, match="PageSize is invalid"):
        await call(server)


async def test_timeout_is_reported_as_unavailable(server, api):
    route = api.get(PATH).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ToolError, match="PropertyMaster API unavailable, try again"):
        await call(server)
    assert route.call_count == 2  # one retry


async def test_unexpected_payload_shape_is_a_readable_error(server, api):
    api.get(PATH).respond(200, json={"something": "else"})
    with pytest.raises(ToolError, match="unexpected response"):
        await call(server)


# ---- input validation: nothing may be sent when the input is bad ------------------------------


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ({"start_date": "10/01/2030"}, "start_date must be a date in YYYY-MM-DD"),
        ({"end_date": "20300110"}, "end_date must be a date in YYYY-MM-DD"),
        ({"start_date": "2030-02-30"}, "start_date must be a date"),
        ({"start_date": "2030-02-01", "end_date": "2030-01-01"}, "end_date must not be before start_date"),
        ({"page": 0}, "page must be 1 or higher"),
        ({"page_size": 0}, "page_size must be between 1 and 100"),
        ({"page_size": 101}, "page_size must be between 1 and 100"),
        ({"property_ids": list(range(51))}, "at most 50"),
    ],
)
async def test_invalid_input_is_rejected_before_any_http_call(server, api, args, message):
    route = api.get(PATH).respond(200, json=page())

    with pytest.raises(ToolError, match=message):
        await call(server, **args)

    assert route.call_count == 0


async def test_non_integer_page_size_is_rejected_by_the_schema(server, api):
    route = api.get(PATH).respond(200, json=page())
    with pytest.raises(ToolError):
        await call(server, page_size="lots")
    assert route.call_count == 0


# ---- token safety -----------------------------------------------------------------------------


async def test_token_never_appears_in_output_or_logs(server, api, token, caplog):
    caplog.set_level(logging.DEBUG)
    api.get(PATH).respond(200, json=page(api_row()))
    ok = await call(server)

    api.get(PATH).respond(400, text=f"bad Bearer {token}")
    with pytest.raises(ToolError) as exc:
        await call(server)

    assert token not in repr(ok)
    assert token not in str(exc.value)
    assert token not in caplog.text


# ---- tool metadata ----------------------------------------------------------------------------


async def test_description_warns_about_all_accessible_properties_and_is_read_only(server):
    tool = next(t for t in await server.list_tools() if t.name == "get_bookings")
    assert "ALL properties the token's user can access" in tool.description
    assert "contact details are never returned" in tool.description
    assert tool.annotations.read_only_hint is True
