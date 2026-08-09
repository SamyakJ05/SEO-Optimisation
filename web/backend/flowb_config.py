"""Feature gate for the DataForSEO (Flow B) integration. Disabled until
DATAFORSEO_ENABLED and both credential env vars are set -- this is the single
source of truth every Flow B route and the frontend defer to."""
import os


def is_flow_b_enabled() -> bool:
    enabled_flag = os.environ.get("DATAFORSEO_ENABLED", "").lower() in ("true", "1")
    login = os.environ.get("DATAFORSEO_LOGIN", "")
    password = os.environ.get("DATAFORSEO_PASSWORD", "")
    return enabled_flag and bool(login) and bool(password)


def get_credentials() -> tuple[str, str]:
    return os.environ.get("DATAFORSEO_LOGIN", ""), os.environ.get("DATAFORSEO_PASSWORD", "")
