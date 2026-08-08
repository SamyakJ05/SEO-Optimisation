"""Pure-logic extraction of SEO-relevant data from rendered HTML."""
import json
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


def extract_seo_data(html: str, base_url: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    base_domain = urlparse(base_url).netloc

    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else None

    meta_desc_tag = soup.find("meta", attrs={"name": "description"})
    meta_description = meta_desc_tag["content"].strip() if meta_desc_tag and meta_desc_tag.get("content") else None

    canonical_tag = soup.find("link", attrs={"rel": "canonical"})
    canonical = canonical_tag["href"].strip() if canonical_tag and canonical_tag.get("href") else None

    headings = {}
    for level in range(1, 7):
        tag_name = f"h{level}"
        headings[tag_name] = [h.get_text(strip=True) for h in soup.find_all(tag_name)]

    og_tags = {}
    twitter_tags = {}
    for meta in soup.find_all("meta"):
        prop = meta.get("property") or meta.get("name")
        if not prop or not meta.get("content"):
            continue
        if prop.startswith("og:"):
            og_tags[prop] = meta["content"]
        elif prop.startswith("twitter:"):
            twitter_tags[prop] = meta["content"]

    json_ld = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or ""
        try:
            parsed = json.loads(raw)
            error = None
        except json.JSONDecodeError as exc:
            parsed = None
            error = str(exc)
        json_ld.append({"raw": raw, "parsed": parsed, "error": error})

    internal_links = []
    external_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
            continue
        absolute = urljoin(base_url, href)
        if urlparse(absolute).netloc == base_domain:
            internal_links.append(absolute)
        else:
            external_links.append(absolute)

    images_missing_alt = sum(1 for img in soup.find_all("img") if not img.get("alt"))

    has_viewport_meta = soup.find("meta", attrs={"name": "viewport"}) is not None

    body = soup.find("body")
    word_count = len(body.get_text(separator=" ", strip=True).split()) if body else 0

    return {
        "title": title,
        "meta_description": meta_description,
        "canonical": canonical,
        "headings": headings,
        "og_tags": og_tags,
        "twitter_tags": twitter_tags,
        "json_ld": json_ld,
        "internal_links": internal_links,
        "external_links": external_links,
        "images_missing_alt": images_missing_alt,
        "has_viewport_meta": has_viewport_meta,
        "word_count": word_count,
    }


def check_broken_links(links: list[str], session=None, timeout: int = 15) -> list[dict]:
    """HEAD each link, falling back to GET if HEAD is disallowed. Never raises."""
    import requests

    session = session or requests.Session()
    results = []
    for url in links:
        status = None
        error = None
        try:
            resp = session.head(url, timeout=timeout, allow_redirects=True)
            status = resp.status_code
            if status == 405:
                resp = session.get(url, timeout=timeout, allow_redirects=True)
                status = resp.status_code
        except requests.RequestException as exc:
            error = str(exc)
        broken = error is not None or (status is not None and status >= 400)
        results.append({"url": url, "status": status, "broken": broken, "error": error})
    return results
