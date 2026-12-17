"""Entry file for the MCP Inspector: `uv run mcp dev dev_server.py`.

`mcp dev` imports this file and looks for a module-level object named `mcp`, `server` or `app`.
The real server is built inside main() (so tests can import server.py without a token), hence this wrapper.
"""

import sys

from propertymaster_mcp.config import ConfigError, load_settings
from propertymaster_mcp.server import build_server

try:
    mcp = build_server(load_settings())
except ConfigError as exc:
    print(f"propertymaster-mcp: {exc}", file=sys.stderr)
    raise SystemExit(1) from None
