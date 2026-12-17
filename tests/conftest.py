import pytest
import respx

from propertymaster_mcp.client import PropertyMasterClient
from propertymaster_mcp.config import load_settings
from propertymaster_mcp.server import build_server

# Obviously fake values, used only in tests. No test touches the network.
FAKE_TOKEN = "fake-test-token-not-a-real-jwt"
BASE_URL = "https://api.test"


@pytest.fixture
def token() -> str:
    return FAKE_TOKEN


@pytest.fixture
def api():
    """A respx router: any request that is not explicitly mocked raises instead of reaching the network."""
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        yield router


@pytest.fixture
def settings():
    return load_settings({"PROPERTYMASTER_API_TOKEN": FAKE_TOKEN, "PROPERTYMASTER_BASE_URL": BASE_URL})


@pytest.fixture
async def client(api, settings):
    c = PropertyMasterClient(settings, retry_delay=0)  # no waiting between attempts in tests
    yield c
    await c.aclose()


@pytest.fixture
def server(settings, client):
    """The real MCP server with every tool registered, backed by the mocked-HTTP client."""
    return build_server(settings, client)
