#!/usr/bin/env python3
"""CLI entrypoint: python run_audit.py --sites config/sites.yaml [--out reports/]"""
import argparse
import datetime
import json
import logging
import os
import sys
from urllib.parse import urlparse

import yaml
from bs4 import BeautifulSoup

from src.ai_readiness import analyze_js_shell, parse_robots_for_ai_crawlers, validate_sitemap
from src.crawler import crawl_site
from src.db import init_db, insert_adhoc_run, insert_run
from src.doctor import print_report, run_checks
from src.performance import run_performance_checks
from src.policy_checks import check_banned_terms
from src.report import build_site_report, render_dashboard
from src.search_console import run_search_console_checks
from src.seo_checks import check_broken_links, extract_seo_data
from src.url_validation import validate_public_url

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("run_audit")


def audit_one_site(site_cfg: dict) -> dict | None:
    domain = site_cfg["domain"]
    try:
        crawl_result = crawl_site(site_cfg)

        successful_pages = [
            page for page in crawl_result["pages"]
            if not page["rendered"]["error"] and not page["raw"]["error"]
        ]
        if not successful_pages:
            logger.error("Crawl failed for %s: no pages fetched successfully", domain)
            return None

        per_page_seo_data = []
        per_page_js_shell = []
        all_internal_links = []
        all_policy_matches = []

        for page in successful_pages:
            page_url = page["path"]

            seo_data = extract_seo_data(page["rendered"]["html"], base_url=page_url)
            per_page_seo_data.append(seo_data)
            all_internal_links.extend(seo_data["internal_links"])

            raw_soup = BeautifulSoup(page["raw"]["text"], "lxml")
            raw_text = raw_soup.get_text(separator=" ", strip=True)
            per_page_js_shell.append(analyze_js_shell(raw_text, page["rendered"]["text"]))

            matches = check_banned_terms(page["rendered"]["text"], site_cfg.get("banned_terms", []))
            for match in matches:
                match["page"] = page_url
            all_policy_matches.extend(matches)

        broken_links = check_broken_links(list(dict.fromkeys(all_internal_links)))

        robots_result = parse_robots_for_ai_crawlers(crawl_result["robots_txt"] or "")
        sitemap_result = validate_sitemap(crawl_result["sitemap_xml"] or "<urlset></urlset>")

        perf_result = run_performance_checks(f"https://{domain}", os.environ.get("PAGESPEED_API_KEY"))
        gsc_result = run_search_console_checks(domain)

        report = build_site_report(
            site_cfg, crawl_result, per_page_seo_data, per_page_js_shell,
            robots_result, sitemap_result, broken_links, all_policy_matches, perf_result,
        )
        report["gsc_result"] = gsc_result
        return report
    except Exception as exc:
        logger.error("Audit failed for %s: %s", domain, exc)
        return None


def build_result_json(report: dict) -> str:
    return json.dumps(report["scores"] | {
        "pages_crawled": report["pages_crawled"],
        "seo_data": report["seo_data"],
        "broken_links": report["broken_links"],
        "ai_result": report["ai_result"],
        "policy_matches": report["policy_matches"],
        "perf_result": report["perf_result"],
        "gsc_result": report["gsc_result"],
        "schema_result": report["schema_result"],
    })


def filter_sites_by_domain(sites: list[dict], domain: str | None) -> list[dict] | None:
    """Returns the filtered site list, or None if --domain was given but didn't match anything."""
    if not domain:
        return sites
    matching = [s for s in sites if s["domain"] == domain]
    return matching if matching else None


def main():
    parser = argparse.ArgumentParser(description="Run SEO/site-health audit across configured sites.")
    parser.add_argument("--sites", required=True, help="Path to sites YAML config")
    parser.add_argument("--out", default="reports", help="Output directory for dashboard.html")
    parser.add_argument("--domain", default=None, help="Audit only this one domain from the config, instead of every configured site")
    parser.add_argument("--adhoc-url", default=None, help="Audit a single arbitrary URL not in the sites config; writes to adhoc_runs instead of audit_runs, never touches the dashboard")
    parser.add_argument("--doctor", action="store_true", help="Run environment pre-flight checks and exit (no audit is performed)")
    args = parser.parse_args()

    if args.doctor:
        checks = run_checks(args.sites, args.out)
        ok = print_report(checks)
        sys.exit(0 if ok else 1)

    if args.adhoc_url:
        try:
            validated_url = validate_public_url(args.adhoc_url)
        except ValueError as exc:
            logger.error("Invalid --adhoc-url: %s", exc)
            sys.exit(1)

        hostname = urlparse(validated_url).hostname
        site_cfg = {"domain": hostname, "display_name": hostname, "extra_paths": [], "banned_terms": [], "max_pages": 5}

        db_path = "audit_history.db"
        init_db(db_path)

        run_timestamp = datetime.datetime.now().isoformat(timespec="seconds")
        logger.info("Auditing (ad-hoc) %s", hostname)
        report = audit_one_site(site_cfg)
        if report is None:
            logger.error("Ad-hoc audit failed for %s", hostname)
            sys.exit(1)

        insert_adhoc_run(
            db_path,
            domain=report["domain"],
            url=validated_url,
            run_timestamp=run_timestamp,
            performance_score=report["scores"]["performance"],
            seo_score=report["scores"]["seo"],
            ai_readiness_score=report["scores"]["ai_readiness"],
            broken_link_count=report["broken_link_count"],
            result_json=build_result_json(report),
        )

        s = report["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"\n{'Domain':<30}{'Overall':<8}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Schema':<8}{'Broken':<8}")
        print(f"{report['domain']:<30}{fmt(s['overall']):<8}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{fmt(s['schema']):<8}{report['broken_link_count']:<8}")
        return

    with open(args.sites) as f:
        config = yaml.safe_load(f)

    filtered_sites = filter_sites_by_domain(config["sites"], args.domain)
    if filtered_sites is None:
        logger.error("--domain %s not found in %s", args.domain, args.sites)
        sys.exit(1)
    config["sites"] = filtered_sites

    os.makedirs(args.out, exist_ok=True)
    db_path = "audit_history.db"
    init_db(db_path)

    run_timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    site_reports = []

    for site_cfg in config["sites"]:
        logger.info("Auditing %s", site_cfg["domain"])
        report = audit_one_site(site_cfg)
        if report is None:
            continue
        site_reports.append(report)
        insert_run(
            db_path,
            domain=report["domain"],
            run_timestamp=run_timestamp,
            performance_score=report["scores"]["performance"],
            seo_score=report["scores"]["seo"],
            ai_readiness_score=report["scores"]["ai_readiness"],
            broken_link_count=report["broken_link_count"],
            result_json=build_result_json(report),
        )

    dashboard_note = ""
    if args.domain is None:
        output_path = os.path.join(args.out, "dashboard.html")
        render_dashboard(site_reports, db_path, "templates/dashboard.html.j2", output_path)
        dashboard_note = f"\nDashboard written to {output_path}"

    print(f"\n{'Domain':<30}{'Overall':<8}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Schema':<8}{'Broken':<8}")
    for r in site_reports:
        s = r["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"{r['domain']:<30}{fmt(s['overall']):<8}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{fmt(s['schema']):<8}{r['broken_link_count']:<8}")
    print(dashboard_note)


if __name__ == "__main__":
    main()
