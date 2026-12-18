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


# ---- .env file handling (reads the real environment, so each test restores it) -----------------


def _clean_env(monkeypatch):
    # setenv then delenv makes monkeypatch remember "was absent" and undo whatever load_dotenv sets
    for name in ("PROPERTYMASTER_API_TOKEN", "PROPERTYMASTER_BASE_URL"):
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)


def test_env_file_in_the_working_directory_is_read(tmp_path, monkeypatch):
    _clean_env(monkeypatch)
    (tmp_path / ".env").write_text("PROPERTYMASTER_API_TOKEN=token-from-file\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert load_settings().api_token.get_secret_value() == "token-from-file"


def test_real_environment_wins_over_the_env_file(tmp_path, monkeypatch):
    _clean_env(monkeypatch)
    (tmp_path / ".env").write_text("PROPERTYMASTER_API_TOKEN=token-from-file\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PROPERTYMASTER_API_TOKEN", "token-from-environment")

    assert load_settings().api_token.get_secret_value() == "token-from-environment"


def test_no_env_file_and_no_variable_fails_fast(tmp_path, monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ConfigError):
        load_settings()


def test_default_base_url_is_the_api_host_not_the_web_app():
    # The web app answers every path with its HTML page, so no tool could work against it.
    assert DEFAULT_BASE_URL == "https://propertymaster-api.azurewebsites.net"
