"""DataForSEO v3 API client -- rank tracking, keyword gap, keyword discovery, backlinks. Best-effort:
returns None on total failure rather than raising, so one failed data type never
aborts the rest of a Flow B run (same contract as src/performance.py).

Endpoint paths and response shapes below follow DataForSEO's documented v3 REST
conventions but were never exercised against a live account -- verify against
real responses once DATAFORSEO_LOGIN/PASSWORD are set, before relying on the
parsed output. The per-call cost constants are approximate placeholders for the
same reason; correct them here once real account pricing is known.
"""
import logging
import time

import requests

logger = logging.getLogger(__name__)

API_BASE = "https://api.dataforseo.com/v3"
MAX_RETRIES = 3
LOCATION_CODE_US = 2840
LANGUAGE_CODE_EN = "en"

RANK_TRACKING_COST_PER_KEYWORD = 0.006
KEYWORD_GAP_COST_PER_COMPETITOR = 0.02
BACKLINKS_SUMMARY_COST = 0.02
KEYWORD_IDEAS_COST_PER_CALL = 0.05


def _post(endpoint: str, payload: list[dict], login: str, password: str) -> dict | None:
    url = f"{API_BASE}/{endpoint}"
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(url, json=payload, auth=(login, password), timeout=30)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                backoff = 2 ** attempt
                logger.warning("DataForSEO %s returned %s, retrying in %ss", endpoint, resp.status_code, backoff)
                time.sleep(backoff)
                continue
            logger.warning("DataForSEO %s failed with status %s: %s", endpoint, resp.status_code, resp.text[:200])
            return None
        except requests.RequestException as exc:
            logger.warning("DataForSEO %s request error (attempt %s): %s", endpoint, attempt, exc)
            time.sleep(2 ** attempt)
    return None


def _first_task_result(response: dict | None) -> list[dict] | None:
    if not response:
        return None
    tasks = response.get("tasks") or []
    if not tasks:
        return None
    result = tasks[0].get("result")
    return result if result else None


def fetch_rank_tracking(domain: str, keywords: list[str], login: str, password: str) -> list[dict] | None:
    if not keywords:
        return []

    results = []
    any_success = False
    for keyword in keywords:
        response = _post(
            "serp/google/organic/live/advanced",
            [{"keyword": keyword, "location_code": LOCATION_CODE_US, "language_code": LANGUAGE_CODE_EN, "device": "desktop"}],
            login, password,
        )
        result = _first_task_result(response)
        if result is None:
            results.append({"keyword": keyword, "position": None})
            continue

        any_success = True
        items = result[0].get("items") or []
        position = None
        for item in items:
            result_domain = item.get("domain") or ""
            if item.get("type") == "organic" and (result_domain == domain or result_domain.endswith("." + domain)):
                position = item.get("rank_absolute")
                break
        results.append({"keyword": keyword, "position": position})

    return results if any_success else None


def fetch_keyword_gap(domain: str, competitors: list[str], login: str, password: str) -> list[dict] | None:
    if not competitors:
        return []

    results = []
    any_success = False
    for competitor in competitors:
        response = _post(
            "dataforseo_labs/google/domain_intersection/live",
            [{"target1": competitor, "target2": domain, "location_code": LOCATION_CODE_US, "language_code": LANGUAGE_CODE_EN}],
            login, password,
        )
        result = _first_task_result(response)
        if result is None:
            continue

        any_success = True
        items = result[0].get("items") or []
        for item in items:
            first = item.get("first_domain_serp_element") or {}
            second = item.get("second_domain_serp_element") or {}
            if first.get("rank_group") is not None and second.get("rank_group") is None:
                results.append({
                    "competitor_domain": competitor,
                    "keyword": item.get("keyword"),
                    "competitor_position": first["rank_group"],
                })

    return results if any_success else None


def fetch_keyword_ideas(seed_keywords: list[str], login: str, password: str) -> list[dict] | None:
    if not seed_keywords:
        return []

    response = _post(
        "dataforseo_labs/google/keyword_ideas/live",
        [{"keywords": seed_keywords, "location_code": LOCATION_CODE_US, "language_code": LANGUAGE_CODE_EN}],
        login, password,
    )
    result = _first_task_result(response)
    if result is None:
        return None

    ideas = []
    items = result[0].get("items") or []
    for item in items:
        keyword = item.get("keyword")
        if not keyword:
            continue
        keyword_info = item.get("keyword_info") or {}
        ideas.append({
            "keyword": keyword,
            "search_volume": keyword_info.get("search_volume"),
            "competition_level": keyword_info.get("competition_level"),
        })
    return ideas


def fetch_backlinks_summary(domain: str, login: str, password: str) -> dict | None:
    response = _post("backlinks/summary/live", [{"target": domain}], login, password)
    result = _first_task_result(response)
    if result is None:
        return None

    summary = result[0]
    return {
        "referring_domains": summary.get("referring_domains"),
        "total_backlinks": summary.get("backlinks"),
    }


def estimate_flow_b_cost(target_keywords: list[str], competitors: list[str]) -> float:
    keyword_ideas_cost = KEYWORD_IDEAS_COST_PER_CALL if target_keywords else 0.0
    return round(
        len(target_keywords) * RANK_TRACKING_COST_PER_KEYWORD
        + len(competitors) * KEYWORD_GAP_COST_PER_COMPETITOR
        + BACKLINKS_SUMMARY_COST
        + keyword_ideas_cost,
        4,
    )
