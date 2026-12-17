"""list_properties tool."""

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from propertymaster_mcp.client import PropertyMasterClient
from propertymaster_mcp.models import PropertiesResult

DESCRIPTION = (
    "List the properties the token's user can access, read-only. Each has a numeric property_id, a name, "
    "a property code, an active flag and the number of active rooms. Use the property_id with "
    "check_availability and get_bookings. Takes no arguments. Guest data is never returned."
)


def register(server: MCPServer, client: PropertyMasterClient) -> None:
    @server.tool(
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False),
    )
    async def list_properties() -> PropertiesResult:
        # "accessible" is limited to the user's own properties. The plain /property list is admin-only
        # and returns every property in the system, so it is deliberately not used here.
        payload = await client.get("/api/v1/property/accessible")
        return PropertiesResult.from_api(payload)
