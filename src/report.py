"""Per-category scoring (0-100) and site report aggregation."""

import datetime

from jinja2 import Environment, FileSystemLoader

from src.db import get_history
from src.schema_checks import check_schema_entities, extract_schema_entities, score_schema


def score_performance(perf_result: dict | None) -> float | None:
    if perf_result is None:
        return None
    scores = [
        s["performance_score"]
        for s in (perf_result.get("mobile"), perf_result.get("desktop"))
        if s and s.get("performance_score") is not None
    ]
    return round(sum(scores) / len(scores), 1) if scores else None


def score_seo(seo_data: dict, broken_links: list[dict]) -> float:
    score = 100.0
    if not seo_data["title"]:
        score -= 10
    if not seo_data["meta_description"]:
        score -= 10
    if not seo_data["canonical"]:
        score -= 10
    if not seo_data["headings"]["h1"]:
        score -= 10
    if not seo_data["has_viewport_meta"]:
        score -= 10
    if any(item["error"] for item in seo_data["json_ld"]):
        score -= 10

    broken_count = sum(1 for link in broken_links if link["broken"])
    score -= min(broken_count, 30)

    score -= min(seo_data["images_missing_alt"] * 2, 20)

    return max(0.0, round(score, 1))


def score_ai_readiness(js_shell_result: dict, robots_result: dict, sitemap_result: dict) -> float:
    score = 40.0 if js_shell_result["is_js_shell"] else 100.0
    disallowed_count = sum(1 for status in robots_result.values() if status == "disallowed")
    score -= disallowed_count * 5
    if not sitemap_result["valid"]:
        score -= 20
    elif sitemap_result["url_count"] == 0 and not sitemap_result.get("is_index", False):
        score -= 10
    return max(0.0, round(score, 1))


def score_ui_ux(seo_data: dict) -> float:
    score = 100.0
    h1_count = len(seo_data["headings"]["h1"])
    if h1_count == 0:
        score -= 30
    elif h1_count > 1:
        score -= 15

    expected_og = {"og:title", "og:description", "og:image"}
    missing_og = expected_og - set(seo_data["og_tags"].keys())
    score -= min(len(missing_og) * 5, 15)

    if not seo_data["twitter_tags"].get("twitter:card"):
        score -= 5

    if seo_data["word_count"] < 200:
        score -= 20

    return max(0.0, round(score, 1))


def score_policy(banned_term_matches: list[dict], banned_terms_configured: list[str]) -> float:
    if not banned_terms_configured:
        return 100.0
    score = 100.0 - (len(banned_term_matches) * 20)
    return max(0.0, round(score, 1))


WEIGHTS = {
    "seo": 0.25,
    "performance": 0.20,
    "policy": 0.15,
    "ai_readiness": 0.15,
    "ui_ux": 0.15,
    "schema": 0.10,
}


def score_overall(scores: dict) -> float | None:
    available = {k: v for k, v in scores.items() if k in WEIGHTS and v is not None}
    if not available:
        return None
    total_weight = sum(WEIGHTS[k] for k in available)
    weighted_sum = sum(WEIGHTS[k] * available[k] for k in available)
    return round(weighted_sum / total_weight, 1)


def build_site_report(
    site_cfg: dict,
    crawl_result: dict,
    per_page_seo_data: list[dict],
    per_page_js_shell: list[dict],
    robots_result: dict,
    sitemap_result: dict,
    broken_links: list[dict],
    policy_matches: list[dict],
    perf_result: dict | None,
) -> dict:
    perf_score = score_performance(perf_result)

    broken_by_url = {link["url"]: link for link in broken_links}

    seo_scores = []
    ui_ux_scores = []
    schema_scores = []
    all_schema_entities = []
    for seo_data in per_page_seo_data:
        page_broken_links = [broken_by_url[u] for u in dict.fromkeys(seo_data["internal_links"]) if u in broken_by_url]
        seo_scores.append(score_seo(seo_data, page_broken_links))
        ui_ux_scores.append(score_ui_ux(seo_data))
        schema_scores.append(score_schema(seo_data["json_ld"]))
        all_schema_entities.extend(check_schema_entities(extract_schema_entities(seo_data["json_ld"])))
    seo_score = round(sum(seo_scores) / len(seo_scores), 1) if seo_scores else 0.0
    ui_ux_score = round(sum(ui_ux_scores) / len(ui_ux_scores), 1) if ui_ux_scores else 0.0
    schema_score = round(sum(schema_scores) / len(schema_scores), 1) if schema_scores else 0.0

    is_js_shell = any(js["is_js_shell"] for js in per_page_js_shell)
    avg_ratio = (
        round(sum(js["ratio"] for js in per_page_js_shell) / len(per_page_js_shell), 3)
        if per_page_js_shell else 0.0
    )
    # Key stays "ratio" (not "avg_ratio") -- templates/dashboard.html.j2 reads
    # ai_result.js_shell.ratio directly; renaming would silently break it.
    aggregated_js_shell = {"is_js_shell": is_js_shell, "ratio": avg_ratio, "pages_checked": len(per_page_js_shell)}
    ai_score = score_ai_readiness(aggregated_js_shell, robots_result, sitemap_result)
    ai_result = {"js_shell": aggregated_js_shell, "robots": robots_result, "sitemap": sitemap_result}

    unique_term_matches = list({match["term"]: match for match in policy_matches}.values())
    policy_score = score_policy(unique_term_matches, site_cfg.get("banned_terms", []))
    broken_count = sum(1 for link in broken_links if link["broken"])

    scores = {
        "performance": perf_score,
        "seo": seo_score,
        "ai_readiness": ai_score,
        "ui_ux": ui_ux_score,
        "policy": policy_score,
        "schema": schema_score,
    }
    scores["overall"] = score_overall(scores)

    return {
        "domain": site_cfg["domain"],
        "display_name": site_cfg.get("display_name", site_cfg["domain"]),
        "scores": scores,
        "broken_link_count": broken_count,
        "pages_crawled": len(per_page_seo_data),
        "seo_data": per_page_seo_data[0] if per_page_seo_data else {},
        "broken_links": [link for link in broken_links if link["broken"]],
        "ai_result": ai_result,
        "policy_matches": policy_matches,
        "perf_result": perf_result,
        "schema_result": {"entities": all_schema_entities},
    }


def render_dashboard(site_reports: list[dict], db_path: str, template_path: str, output_path: str) -> None:
    for report in site_reports:
        report["history"] = get_history(db_path, report["domain"])

    env = Environment(loader=FileSystemLoader(searchpath="."), autoescape=True)
    template = env.get_template(template_path)
    html = template.render(
        site_reports=site_reports,
        generated_at=datetime.datetime.now().isoformat(timespec="seconds"),
    )

    with open(output_path, "w") as f:
        f.write(html)
