"""Guards that keep this server read-only as tools are added."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "propertymaster_mcp"

# Any HTTP verb other than GET, as a call: client.post(...), http.request("POST", ...), etc.
FORBIDDEN_CALL = re.compile(r"\.(post|put|patch|delete|send|stream)\s*\(", re.IGNORECASE)
FORBIDDEN_VERB = re.compile(r"""["'](POST|PUT|PATCH|DELETE)["']""")


def test_no_source_file_uses_a_write_http_method():
    offenders = []
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if FORBIDDEN_CALL.search(text) or FORBIDDEN_VERB.search(text):
            offenders.append(path.name)
    assert offenders == []


async def test_every_registered_tool_is_marked_read_only(server):
    tools = await server.list_tools()
    assert tools, "no tools registered"
    for tool in tools:
        assert tool.annotations is not None and tool.annotations.read_only_hint is True, tool.name
        assert tool.annotations.destructive_hint is False, tool.name
