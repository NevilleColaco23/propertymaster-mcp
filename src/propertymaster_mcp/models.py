"""Trimmed output models returned by the tools.

Each model lists only the fields we choose to expose. Everything else the API sends (guest ids,
staff ids, special requests, cancellation reasons, ...) is dropped here, so it can never reach the model.
"""

from typing import Any

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel


def _lower_keys(raw: Any) -> dict[str, Any]:
    """The API sends camelCase keys; match them case-insensitively so a casing change cannot break us."""
    return {str(k).lower(): v for k, v in raw.items()} if isinstance(raw, dict) else {}


def _day(value: Any) -> str | None:
    """'2030-01-10T00:00:00Z' -> '2030-01-10'."""
    return value[:10] if isinstance(value, str) and len(value) >= 10 else None


class PropertySummary(BaseModel):
    property_id: int
    name: str | None
    property_code: str | None
    active: bool
    active_room_count: int | None

    @classmethod
    def from_api(cls, raw: Any) -> "PropertySummary":
        d = _lower_keys(raw)
        rooms = d.get("rooms")
        return cls(
            property_id=d["id"],
            name=d.get("name"),
            property_code=d.get("propertycode"),
            active=bool(d.get("active")),
            active_room_count=(
                sum(1 for r in rooms if _lower_keys(r).get("active")) if isinstance(rooms, list) else None
            ),
        )


class PropertiesResult(BaseModel):
    count: int
    properties: list[PropertySummary]

    @classmethod
    def from_api(cls, payload: Any) -> "PropertiesResult":
        results = _lower_keys(payload).get("results")
        if not isinstance(results, list):
            raise ToolError("PropertyMaster API returned an unexpected response")
        try:
            # Deleted properties are not useful to an assistant; the API should not send them, but be safe.
            properties = [PropertySummary.from_api(r) for r in results if not _lower_keys(r).get("isdeleted")]
        except (KeyError, ValueError):
            raise ToolError("PropertyMaster API returned an unexpected response") from None
        return cls(count=len(properties), properties=properties)


class AvailableRoom(BaseModel):
    code: str
    name: str | None
    type: str | None
    capacity: int | None
    price_per_night: float | None

    @classmethod
    def from_api(cls, raw: Any) -> "AvailableRoom":
        d = _lower_keys(raw)
        return cls(
            code=d["roomcode"],
            name=d.get("roomname"),
            type=d.get("roomtype"),
            capacity=d.get("capacity"),
            price_per_night=d.get("pricepernight"),
        )


class AvailabilityResult(BaseModel):
    property_id: int
    check_in: str
    check_out: str
    nights: int
    available_count: int
    rooms: list[AvailableRoom]

    @classmethod
    def from_api(cls, payload: Any, property_id: int, check_in: str, check_out: str, nights: int) -> "AvailabilityResult":
        if not isinstance(payload, list):
            raise ToolError("PropertyMaster API returned an unexpected response")
        try:
            rooms = [AvailableRoom.from_api(r) for r in payload]
        except (KeyError, ValueError):
            raise ToolError("PropertyMaster API returned an unexpected response") from None
        return cls(
            property_id=property_id,
            check_in=check_in,
            check_out=check_out,
            nights=nights,
            available_count=len(rooms),
            rooms=rooms,
        )


class BookingSummary(BaseModel):
    booking_id: str | None
    room: str | None
    check_in: str | None
    check_out: str | None
    guests: int | None
    total_price: float | None
    status: str  # "confirmed" or "cancelled"
    confirmed: bool

    @classmethod
    def from_api(cls, raw: Any) -> "BookingSummary":
        d = _lower_keys(raw)
        booking_id = d.get("bookingid") or d.get("_id")
        return cls(
            booking_id=str(booking_id) if booking_id is not None else None,
            room=d.get("roomnumber"),
            check_in=_day(d.get("checkindate")),
            check_out=_day(d.get("checkoutdate")),
            guests=d.get("numberofguests"),
            total_price=d.get("totalprice"),
            # The API documents that older bookings have no status and count as confirmed.
            status=d.get("status") or "confirmed",
            confirmed=bool(d.get("isconfirmed")),
        )


class BookingsResult(BaseModel):
    total_count: int  # all bookings matching the filters, across every page
    page: int
    page_size: int
    returned: int  # how many are in `bookings` on this page
    bookings: list[BookingSummary]

    @classmethod
    def from_api(cls, payload: Any, page: int, page_size: int) -> "BookingsResult":
        body = _lower_keys(payload)
        results = body.get("results")
        if not isinstance(results, list):
            raise ToolError("PropertyMaster API returned an unexpected response")
        # Never return more than the caller asked for, whatever the API sent.
        bookings = [BookingSummary.from_api(r) for r in results[:page_size]]
        total = body.get("totalrowcount")
        return cls(
            total_count=total if isinstance(total, int) else len(results),
            page=page,
            page_size=page_size,
            returned=len(bookings),
            bookings=bookings,
        )
