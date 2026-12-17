import pytest

from propertymaster_mcp.config import DEFAULT_BASE_URL, ConfigError, load_settings

# Obviously fake value, used only in tests.
FAKE_TOKEN = "fake-test-token-not-a-real-jwt"


def test_missing_token_fails_fast():
    with pytest.raises(ConfigError, match="PROPERTYMASTER_API_TOKEN"):
        load_settings({})


def test_blank_token_fails_fast():
    with pytest.raises(ConfigError):
        load_settings({"PROPERTYMASTER_API_TOKEN": "   "})


def test_default_base_url():
    settings = load_settings({"PROPERTYMASTER_API_TOKEN": FAKE_TOKEN})
    assert settings.base_url == DEFAULT_BASE_URL


def test_base_url_override_has_trailing_slash_removed():
    settings = load_settings(
        {"PROPERTYMASTER_API_TOKEN": FAKE_TOKEN, "PROPERTYMASTER_BASE_URL": "http://localhost:5000/"}
    )
    assert settings.base_url == "http://localhost:5000"


def test_base_url_must_be_http():
    with pytest.raises(ConfigError, match="https://"):
        load_settings({"PROPERTYMASTER_API_TOKEN": FAKE_TOKEN, "PROPERTYMASTER_BASE_URL": "ftp://x"})


def test_bearer_prefix_is_stripped():
    settings = load_settings({"PROPERTYMASTER_API_TOKEN": f"Bearer {FAKE_TOKEN}"})
    assert settings.api_token.get_secret_value() == FAKE_TOKEN


def test_token_is_hidden_in_repr_and_str():
    settings = load_settings({"PROPERTYMASTER_API_TOKEN": FAKE_TOKEN})
    assert FAKE_TOKEN not in repr(settings)
    assert FAKE_TOKEN not in str(settings)
