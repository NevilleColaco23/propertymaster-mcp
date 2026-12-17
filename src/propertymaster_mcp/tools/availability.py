"""check_availability tool."""

from datetime import datetime
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from propertymaster_mcp.client import PropertyMasterClient
from propertymaster_mcp.models import AvailabilityResult

MAX_NIGHTS = 60  # the same limit the PropertyMaster API enforces

DESCRIPTION = (
    "Check which rooms of one property are free for a stay, read-only. Give the property_id (from "
    "list_properties), the check-in date and the check-out date (YYYY-MM-DD). The check-out day is "
    "not a night: a stay from the 10th to the 12th is 2 nights. Returns the free rooms with code, "
    "name, type, capacity and price per night. Rooms that are booked (cancelled bookings do not "
    "count) or blocked for maintenance are left out. An empty list means nothing is free."
)


def _parse_date(name: str, value: str) -> datetime:
    try:
        # strptime with an explicit format is strict: date.fromisoformat also accepts '20300110'.
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ToolError(f"{name} must be a date in YYYY-MM-DD format, for example 2030-01-31") from None


def validate_inputs(property_id: int, check_in: str, check_out: str) -> int:
    """Check every input before any HTTP call. Returns the number of nights."""
    if property_id == 0:
        # 0 means "not given" to the API. Negative ids are real (the demo property is -1).
        raise ToolError("property_id is required; use list_properties to find it")
    start = _parse_date("check_in", check_in)
    end = _parse_date("check_out", check_out)
    if end <= start:
        raise ToolError("check_out must be after check_in")
    nights = (end - start).days
    if nights > MAX_NIGHTS:
        raise ToolError(f"A stay can be at most {MAX_NIGHTS} nights")
    return nights


def register(server: MCPServer, client: PropertyMasterClient) -> None:
    @server.tool(
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False),
    )
    async def check_availability(
        property_id: Annotated[int, Field(description="Property id from list_properties")],
        check_in: Annotated[str, Field(description="First night, YYYY-MM-DD")],
        check_out: Annotated[str, Field(description="Departure day, YYYY-MM-DD, after check_in")],
    ) -> AvailabilityResult:
        nights = validate_inputs(property_id, check_in, check_out)
        payload = await client.get(
            "/api/v1/Rooms/availability",
            {"propertyId": property_id, "checkIn": check_in, "checkOut": check_out},
        )
        return AvailabilityResult.from_api(payload, property_id, check_in, check_out, nights)
