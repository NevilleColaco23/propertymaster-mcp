"""MCP server entry point (stdio transport)."""

import logging
import sys

from mcp.server.mcpserver import MCPServer

from propertymaster_mcp.client import PropertyMasterClient
from propertymaster_mcp.config import ConfigError, Settings, load_settings, seconds_until_expiry
from propertymaster_mcp.tools import availability, bookings, search

logger = logging.getLogger("propertymaster_mcp")

INSTRUCTIONS = "Read-only access to PropertyMaster. No tool can create, change or delete anything."


EXPIRED_NOTE = (
    " WARNING: the API token this server was started with has already expired, so every tool will fail "
    "with 'Token expired or invalid'. Tell the user to issue a new token and restart the server."
)


def build_server(settings: Settings, client: PropertyMasterClient | None = None) -> MCPServer:
    """Create the server and register every tool. Tests pass their own client."""
    remaining = seconds_until_expiry(settings.api_token.get_secret_value())
    expired = remaining is not None and remaining <= 0
    server = MCPServer("propertymaster", instructions=INSTRUCTIONS + (EXPIRED_NOTE if expired else ""))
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

    _log_token_lifetime(settings)
    build_server(settings).run()  # stdio is the default transport


def _log_token_lifetime(settings: Settings) -> None:
    """Say how long the token has left. Access tokens are short-lived (15 minutes by default)."""
    remaining = seconds_until_expiry(settings.api_token.get_secret_value())
    if remaining is None:
        return
    if remaining <= 0:
        logger.warning("The API token has EXPIRED. Issue a new one and restart; every tool will fail until then.")
    else:
        logger.info("The API token expires in about %d minute(s).", max(1, round(remaining / 60)))


if __name__ == "__main__":
    main()
