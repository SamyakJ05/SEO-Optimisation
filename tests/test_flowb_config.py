from web.backend.flowb_config import get_credentials, is_flow_b_enabled


def _clear(monkeypatch):
    for var in ("DATAFORSEO_ENABLED", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"):
        monkeypatch.delenv(var, raising=False)


def test_disabled_when_no_env_vars_set(monkeypatch):
    _clear(monkeypatch)
    assert is_flow_b_enabled() is False


def test_disabled_when_flag_true_but_no_credentials(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_ENABLED", "true")
    assert is_flow_b_enabled() is False


def test_disabled_when_credentials_set_but_flag_false(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")
    assert is_flow_b_enabled() is False


def test_enabled_when_flag_true_and_both_credentials_set(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_ENABLED", "true")
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")
    assert is_flow_b_enabled() is True


def test_enabled_flag_accepts_1_as_truthy(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_ENABLED", "1")
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")
    assert is_flow_b_enabled() is True


def test_get_credentials_returns_env_values(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")
    assert get_credentials() == ("user", "pass")
