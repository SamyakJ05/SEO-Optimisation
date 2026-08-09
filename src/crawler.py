"""Fetches raw (non-JS) and JS-rendered HTML for each configured site."""
import logging
from urllib.parse import urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

NON_HTML_EXTENSIONS = (
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".css", ".js",
    ".zip", ".mp4", ".mp3", ".ico", ".woff", ".woff2",
)


def _extract_same_domain_links(html: str, base_url: str) -> list[str]:
    """Pure helper: same-domain <a href> targets from rendered HTML, normalized
    (fragment stripped) and filtered to likely HTML pages, for BFS crawl expansion.
    Deliberately separate from seo_checks.extract_seo_data to avoid computing
    full SEO data twice per page (once for traversal, once for scoring)."""
    soup = BeautifulSoup(html, "lxml")
    base_domain = urlparse(base_url).netloc
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
            continue
        absolute = urljoin(base_url, href)
        absolute, _ = urldefrag(absolute)
        parsed = urlparse(absolute)
        if parsed.netloc != base_domain:
            continue
        path_lower = parsed.path.lower()
        if any(path_lower.endswith(ext) for ext in NON_HTML_EXTENSIONS):
            continue
        links.append(absolute)
    return links


def _normalize_url(url: str) -> str:
    """Strip fragment, coerce scheme to https, and ensure a non-empty path (a bare
    domain becomes "/") -- so the same logical page is never visited twice under
    different-looking URL strings (e.g. "https://x.com" vs "https://x.com/",
    or an http:// link on an otherwise-https site)."""
    without_fragment, _ = urldefrag(url)
    parsed = urlparse(without_fragment)
    path = parsed.path or "/"
    return parsed._replace(scheme="https", path=path).geturl()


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
    max_pages = max(1, site_cfg.get("max_pages", 20))

    seed_paths = ["/"] + list(site_cfg.get("extra_paths", []))
    seed_urls = [
        _normalize_url(base_url if path == "/" else f"{base_url.rstrip('/')}/{path.lstrip('/')}")
        for path in seed_paths
    ]

    queue: list[str] = list(seed_urls)
    visited: set[str] = set()
    pages = []

    while queue and len(visited) < max_pages:
        url = queue.pop(0)
        normalized = _normalize_url(url)
        if normalized in visited:
            continue
        visited.add(normalized)

        try:
            raw = fetch_raw_html(normalized)
            rendered = fetch_rendered_html(normalized)
            pages.append({"path": normalized, "raw": raw, "rendered": rendered})
            if rendered["html"]:
                discovered = _extract_same_domain_links(rendered["html"], normalized)
                for link in discovered:
                    normalized_link = _normalize_url(link)
                    if normalized_link not in visited and normalized_link not in queue:
                        queue.append(normalized_link)
        except Exception as exc:
            logger.warning("Page crawl failed for %s: %s", normalized, exc)
            pages.append({"path": normalized, "raw": {"text": "", "status": None, "error": str(exc)},
                          "rendered": {"text": "", "html": "", "error": str(exc)}})

    robots_txt = fetch_text_url(f"{base_url}/robots.txt")
    sitemap_xml = fetch_text_url(f"{base_url}/sitemap.xml")

    return {"domain": domain, "pages": pages, "robots_txt": robots_txt, "sitemap_xml": sitemap_xml}
