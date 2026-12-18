# propertymaster-mcp

A small, **read-only** [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server for
[PropertyMaster](https://github.com/NevilleColaco23/PropertyMasterLTD), a property and hotel management system.
It lets an AI assistant such as Claude Desktop look up properties, check room availability and list bookings by
calling the deployed PropertyMaster API.

- Python 3.12, official `mcp` SDK (2.x), `httpx`, `pydantic`. Runs over **stdio** only.
- **GET requests only.** No tool can create, change or delete anything. A test fails the build if a write HTTP method
  appears in the source.
- Guest names and contact details are never returned.

## Tools

| Tool | What it does | API endpoint |
| --- | --- | --- |
| `list_properties` | Lists the properties the token's user can access (id, name, code, active flag, active room count). | `GET /api/v1/property/accessible` |
| `check_availability(property_id, check_in, check_out)` | Free rooms of one property for a stay: code, name, type, capacity, price per night. Dates are `YYYY-MM-DD`; the check-out day is not a night; at most 60 nights. | `GET /api/v1/Rooms/availability` |
| `get_bookings(start_date?, end_date?, property_ids?, page=1, page_size=20)` | Bookings for **all properties the token's user can access** (or only `property_ids`). Returns booking id, room, check-in/out, guests, price, status, confirmed flag and the total count. `page_size` is 1 to 100. | `GET /api/v1/Bookings/GetBookings` |

Things worth knowing:

- `start_date` / `end_date` of `get_bookings` filter on the date the booking was **made**, not on the stay dates. This
  is how the API works.
- If the user has no access to the requested `property_ids`, the API returns an empty list rather than an error.
- `check_availability` needs the `GET /api/v1/Rooms/availability` endpoint, which was added to the backend after the
  first release. A PropertyMaster deployment without it answers 404.

### Errors

Errors are returned as short messages, never stack traces. The API token is never logged or returned.

| Situation | Message |
| --- | --- |
| 401 | `Token expired or invalid, issue a new one` |
| 403 | `No access to that property` |
| 400 / 404 | The message from the API |
| Timeout, connection error, 5xx | `PropertyMaster API unavailable, try again` |
| Bad input (dates, page size, ...) | A message naming the field; **no request is sent** |

Timeouts, connection errors and 5xx responses are retried once. The timeout is 10 seconds.

## Setup

You need [uv](https://docs.astral.sh/uv/) (it also downloads the right Python for you).

```powershell
winget install --id astral-sh.uv -e       # once; then open a new terminal
git clone https://github.com/NevilleColaco23/propertymaster-mcp.git
cd propertymaster-mcp
uv sync
copy .env.example .env                    # then edit .env
```

### Environment variables

| Variable | Required | Meaning |
| --- | --- | --- |
| `PROPERTYMASTER_API_TOKEN` | **yes** | A JWT for a PropertyMaster user. The server refuses to start without it. |
| `PROPERTYMASTER_BASE_URL` | no | Defaults to `https://propertymaster-api.azurewebsites.net` (the API, not the web app at `www.propertymasterpro.com.de`). |

They can be set as real environment variables or in a `.env` file in the folder the server runs from. Real
environment variables win over `.env`. `.env` is git-ignored.

### Getting a token

Use a **read-only API token** for a **low-privilege demo user**. It can only make `GET` requests, expires on its own
(30 days by default, 90 at most) and can be revoked at any time. Create one with two calls (use
any HTTP client, and replace the placeholders):

```text
# 1. sign in normally; the response has "accessToken" (valid for 15 minutes)
POST /api/v1/account/login
     {"username": "<demo user>", "password": "<password>"}

# 2. use it once to create the API token (it asks for the password again; system admins cannot create one)
POST /api/v1/account/api-tokens         Authorization: Bearer <accessToken>
     {"name": "Claude Desktop", "password": "<password>", "expiresInDays": 30}
```

The second response has an `accessToken`: **that** is the value for `PROPERTYMASTER_API_TOKEN`. It is shown once and
the API does not keep it, so copy it straight into `.env`. To list your tokens use `GET /api/v1/account/api-tokens`;
to revoke one use `DELETE /api/v1/account/api-tokens/{id}` (with a normal sign-in token). Read-only API tokens need a
PropertyMaster version that includes them (`docs/api-tokens.md` in the backend repository).

If your PropertyMaster does not have them yet, you can paste the ordinary sign-in `accessToken` from step 1 instead,
but it **expires after 15 minutes** (`Jwt:AccessTokenMinutes`): every tool then answers
`Token expired or invalid, issue a new one`, and you have to put a fresh token in `.env` and restart the MCP client.

At startup this server reads the token's `exp` claim (it only decodes it, and reads no other claim) and writes either
`The API token expires in about N minute(s)` or `The API token has EXPIRED` to its log. If the token has already
expired it also tells the AI model, so the assistant can say "the token expired" instead of reporting a vague
failure. In Claude Desktop the log is under `%APPDATA%\Claude\logs\`. This server does not log in or refresh tokens
by itself.

## Connect to Claude Desktop

1. Put your token in `.env` in the project folder (see above).
2. Open `%APPDATA%\Claude\claude_desktop_config.json` (Claude Desktop: Settings, Developer, Edit Config) and add:

```json
{
  "mcpServers": {
    "propertymaster": {
      "command": "uv",
      "args": ["--directory", "C:\\path\\to\\propertymaster-mcp", "run", "propertymaster-mcp"]
    }
  }
}
```

3. Replace the path with where you cloned the repo (double backslashes in JSON). `--directory` makes the server run
   from that folder, which is where it finds `.env`, so the token does not have to be written into the config file.
4. Restart Claude Desktop. The three tools appear under the tools menu.

If Claude Desktop reports that it cannot find `uv`, use the full path as `command`, for example
`C:\\Users\\<you>\\AppData\\Local\\Microsoft\\WinGet\\Links\\uv.exe` (run `where.exe uv` to see it).

Example prompts (demo data):

- "Which properties can I see?"
- "Is anything free at Demo Seaside Hotel from 2030-01-10 to 2030-01-12?"
- "List the bookings made in January 2030, 10 per page."

## Development

```powershell
uv run pytest                      # all tests; they use mocked HTTP and never touch the network
uv run mcp dev dev_server.py       # opens the MCP Inspector (needs Node.js) to call the tools by hand
uv run propertymaster-mcp          # runs the server on stdio, as Claude Desktop does
```

The first `mcp dev` run downloads the Inspector through `npx`, so it needs Node.js and network access. It prints a
local URL (port 6274) with a one-time token; open it, connect, and the three tools are listed.

`dev_server.py` exists only because `mcp dev` needs a module-level server object; the real entry point is
`propertymaster_mcp.server:main`. VS Code launch and test settings are in `.vscode/`.

Layout:

```text
src/propertymaster_mcp/
  server.py        builds the server and registers the tools; main() is the entry point
  config.py        environment variables, fail-fast on a missing token
  client.py        the only code that does HTTP: GET only, timeout, one retry, error mapping
  models.py        the trimmed output models (what each tool is allowed to return)
  tools/           one module per tool: search.py, availability.py, bookings.py
tests/             pytest + respx
```

## Security notes

- **Use a low-privilege demo user.** The server can read whatever that user can read, and `get_bookings` covers every
  property the user can access. Do not use an admin account.
- **Never commit tokens.** `.env` is in `.gitignore`; `.env.example` holds placeholders only. If a token is ever
  committed or pasted somewhere public, treat it as leaked and let it expire or sign the user out everywhere.
- **Anything a tool returns goes to the AI model**, and to whoever runs it. The output models in `models.py` are an
  allow-list: fields not listed there (guest ids, staff ids, special requests, cancellation reasons, contact data)
  are dropped before they reach the model.
- The token is held as a `SecretStr`, sent only in the `Authorization` header, scrubbed from API error text and kept
  out of logs. Logs go to stderr (stdout carries the MCP protocol) and contain only method, path and status.
- Read-only by construction: the HTTP client has no method other than GET, and a test scans the source for write verbs.

## License

[MIT](LICENSE)
