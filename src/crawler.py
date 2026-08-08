"""Fetches raw (non-JS) and JS-rendered HTML for each configured site."""
import logging

import requests
from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def fetch_raw_html(url: str, timeout: int = 15) -> dict:
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        return {"text": resp.text, "status": resp.status_code, "error": None}
    except requests.RequestException as exc:
        logger.warning("Raw fetch failed for %s: %s", url, exc)
        return {"text": "", "status": None, "error": str(exc)}


def fetch_rendered_html(url: str, timeout_ms: int = 15000) -> dict:
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(user_agent=USER_AGENT)
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            text = page.evaluate("document.body.innerText")
            html = page.content()
            browser.close()
            return {"text": text, "html": html, "error": None}
    except Exception as exc:  # Playwright raises various error types
        logger.warning("Rendered fetch failed for %s: %s", url, exc)
        return {"text": "", "html": "", "error": str(exc)}


def fetch_text_url(url: str, timeout: int = 15) -> str | None:
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        if resp.status_code >= 400:
            return None
        return resp.text
    except requests.RequestException as exc:
        logger.warning("Text fetch failed for %s: %s", url, exc)
        return None


def crawl_site(site_cfg: dict) -> dict:
    domain = site_cfg["domain"]
    base_url = f"https://{domain}"
    paths = ["/"] + list(site_cfg.get("extra_paths", []))

    pages = []
    for path in paths:
        url = base_url if path == "/" else f"{base_url.rstrip('/')}/{path.lstrip('/')}"
        try:
            raw = fetch_raw_html(url)
            rendered = fetch_rendered_html(url)
            pages.append({"path": path, "raw": raw, "rendered": rendered})
        except Exception as exc:
            logger.warning("Page crawl failed for %s%s: %s", domain, path, exc)
            pages.append({"path": path, "raw": {"text": "", "status": None, "error": str(exc)},
                          "rendered": {"text": "", "html": "", "error": str(exc)}})

    robots_txt = fetch_text_url(f"{base_url}/robots.txt")
    sitemap_xml = fetch_text_url(f"{base_url}/sitemap.xml")

    return {"domain": domain, "pages": pages, "robots_txt": robots_txt, "sitemap_xml": sitemap_xml}
