"""MCP server entry point (stdio transport)."""

import logging
import sys

from mcp.server.mcpserver import MCPServer

from propertymaster_mcp.client import PropertyMasterClient
from propertymaster_mcp.config import ConfigError, Settings, load_settings
from propertymaster_mcp.tools import availability, bookings, search

INSTRUCTIONS = "Read-only access to PropertyMaster. No tool can create, change or delete anything."


def build_server(settings: Settings, client: PropertyMasterClient | None = None) -> MCPServer:
    """Create the server and register every tool. Tests pass their own client."""
    server = MCPServer("propertymaster", instructions=INSTRUCTIONS)
    client = client or PropertyMasterClient(settings)
    search.register(server, client)
    availability.register(server, client)
    bookings.register(server, client)
    return server


def main() -> None:
    # stdout carries the MCP protocol, so anything else must go to stderr.
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"propertymaster-mcp: {exc}", file=sys.stderr)
        raise SystemExit(1) from None

    build_server(settings).run()  # stdio is the default transport


if __name__ == "__main__":
    main()
