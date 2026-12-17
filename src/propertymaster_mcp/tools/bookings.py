"""get_bookings tool."""

from datetime import datetime
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from propertymaster_mcp.client import PropertyMasterClient
from propertymaster_mcp.models import BookingsResult

MAX_PAGE_SIZE = 100
MAX_PROPERTY_IDS = 50

DESCRIPTION = (
    "List bookings from PropertyMaster, read-only. Returns bookings for ALL properties the token's "
    "user can access, unless property_ids narrows it to some of them. Each booking has: booking id, "
    "room, check-in and check-out date, number of guests, total price, status and a confirmed flag. "
    "Guest names and contact details are never returned. The response also has the total count of "
    "matching bookings across all pages. start_date and end_date filter on the date the booking was "
    "MADE (inclusive), not on the stay dates. If the user has no access to the requested properties, "
    "the result is simply empty."
)


def _parse_date(name: str, value: str | None) -> str | None:
    if value is None:
        return None
    try:
        # strptime with an explicit format is strict: date.fromisoformat also accepts '20300110'.
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ToolError(f"{name} must be a date in YYYY-MM-DD format, for example 2030-01-31") from None


def validate_inputs(
    start_date: str | None,
    end_date: str | None,
    property_ids: list[int] | None,
    page: int,
    page_size: int,
) -> tuple[str | None, str | None]:
    """Check every input before any HTTP call. Returns the normalised dates."""
    start = _parse_date("start_date", start_date)
    end = _parse_date("end_date", end_date)
    if start and end and end < start:
        raise ToolError("end_date must not be before start_date")
    if page < 1:
        raise ToolError("page must be 1 or higher")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ToolError(f"page_size must be between 1 and {MAX_PAGE_SIZE}")
    if property_ids is not None and len(property_ids) > MAX_PROPERTY_IDS:
        raise ToolError(f"property_ids can hold at most {MAX_PROPERTY_IDS} ids")
    return start, end


def register(server: MCPServer, client: PropertyMasterClient) -> None:
    @server.tool(
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False),
    )
    async def get_bookings(
        start_date: Annotated[str | None, Field(description="Earliest booking-made date, YYYY-MM-DD")] = None,
        end_date: Annotated[str | None, Field(description="Latest booking-made date, YYYY-MM-DD")] = None,
        property_ids: Annotated[
            list[int] | None, Field(description="Only these property ids. Omit for every property you can access")
        ] = None,
        page: Annotated[int, Field(description="Page number, starting at 1")] = 1,
        page_size: Annotated[int, Field(description="Bookings per page, 1 to 100")] = 20,
    ) -> BookingsResult:
        start, end = validate_inputs(start_date, end_date, property_ids, page, page_size)
        payload = await client.get(
            "/api/v1/Bookings/GetBookings",
            {
                "PageIndex": page,
                "PageSize": page_size,
                "StartDate": start,
                "EndDate": end,
                "PropertyIds": property_ids or None,
            },
        )
        return BookingsResult.from_api(payload, page, page_size)
