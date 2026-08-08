"""Google PageSpeed Insights API v5 wrapper. Gracefully skips if unconfigured."""
import logging
import time

import requests

logger = logging.getLogger(__name__)

PSI_ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
CATEGORIES = ["PERFORMANCE", "SEO", "ACCESSIBILITY", "BEST_PRACTICES"]
MAX_RETRIES = 3


def _call_psi(url: str, strategy: str, api_key: str) -> dict | None:
    params = {"url": url, "key": api_key, "strategy": strategy}
    for category in CATEGORIES:
        params.setdefault("category", [])
    params["category"] = CATEGORIES

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(PSI_ENDPOINT, params=params, timeout=30)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                backoff = 2 ** attempt
                logger.warning("PSI %s returned %s, retrying in %ss", strategy, resp.status_code, backoff)
                time.sleep(backoff)
                continue
            logger.warning("PSI %s failed with status %s: %s", strategy, resp.status_code, resp.text[:200])
            return None
        except requests.RequestException as exc:
            logger.warning("PSI %s request error (attempt %s): %s", strategy, attempt, exc)
            time.sleep(2 ** attempt)
    return None


def _extract_strategy_result(psi_response: dict) -> dict:
    lighthouse = psi_response.get("lighthouseResult", {})
    categories = lighthouse.get("categories", {})
    audits = lighthouse.get("audits", {})

    def cat_score(key):
        cat = categories.get(key)
        return round(cat["score"] * 100, 1) if cat and cat.get("score") is not None else None

    def audit_value(key):
        audit = audits.get(key)
        return audit.get("numericValue") if audit else None

    return {
        "performance_score": cat_score("performance"),
        "seo_score": cat_score("seo"),
        "accessibility_score": cat_score("accessibility"),
        "best_practices_score": cat_score("best-practices"),
        "lcp_ms": audit_value("largest-contentful-paint"),
        "cls": audit_value("cumulative-layout-shift"),
        "tbt_ms": audit_value("total-blocking-time"),
        "ttfb_ms": audit_value("server-response-time"),
    }


def run_performance_checks(url: str, api_key: str | None) -> dict | None:
    if not api_key:
        logger.warning("PAGESPEED_API_KEY not set — skipping performance checks for %s", url)
        return None

    mobile_raw = _call_psi(url, "mobile", api_key)
    time.sleep(2)
    desktop_raw = _call_psi(url, "desktop", api_key)

    if mobile_raw is None and desktop_raw is None:
        return None

    return {
        "mobile": _extract_strategy_result(mobile_raw) if mobile_raw else None,
        "desktop": _extract_strategy_result(desktop_raw) if desktop_raw else None,
    }
