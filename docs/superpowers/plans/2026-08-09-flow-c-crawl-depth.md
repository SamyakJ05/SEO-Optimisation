# Flow C: Multi-page Crawl Depth Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend the crawler to discover and audit additional pages per site (breadth-first
from the homepage, following same-domain links, capped by a configurable `max_pages`), and
aggregate every score category across all successfully-crawled pages instead of scoring the
homepage alone.

**Architecture:** `src/crawler.py`'s `crawl_site` becomes a BFS loop with a new pure helper,
`_extract_same_domain_links`, for link discovery. `src/report.py`'s `build_site_report`
moves from single-page inputs to per-page lists and does the cross-page averaging
internally — `score_seo`/`score_ui_ux`/`score_ai_readiness`/`score_policy` keep their
existing signatures unchanged, `build_site_report` just calls them once per page (or once
with pre-aggregated input, for `score_ai_readiness`) and averages. `run_audit.py`'s
`audit_one_site` loops over every successfully-crawled page instead of indexing
`pages[0]`.

**Tech Stack:** Same as the existing project — no new dependencies.

## Global Constraints

- No changes to the web dashboard (`web/backend/`, `web/frontend/`) or
  `templates/dashboard.html.j2` — Site Detail keeps showing aggregated site-level scores,
  no per-page breakdown UI in this pass.
- `ai_result.js_shell`'s `ratio` key name is preserved (NOT renamed to `avg_ratio`) even
  though it now holds an average across pages — both `templates/dashboard.html.j2:78`
  (`site.ai_result.js_shell.ratio`) and the general JSON shape read the same key name, and
  renaming it would silently break the existing static dashboard template's JS-shell issue
  line. Document in code that it's now an average, keep the key name stable.
- `report["seo_data"]` stays a single dict (not a list) — the homepage's (first-crawled
  page's) `seo_data`, used as-is by the existing dashboard template and the web frontend's
  `SiteDetail.tsx` (`report.seo_data?.title` etc.), both of which expect one page's fields,
  not a per-page breakdown.
- No live network calls, no live subprocess calls, no live Playwright/Chromium launches in
  any test.
- All commands run from the repo root with the existing venv activated
  (`source venv/bin/activate`).
- Spec: `docs/superpowers/specs/2026-08-09-flow-c-crawl-depth-design.md`.

---

## File Structure

```
src/
  crawler.py           (modified: Tasks 1-2)
  report.py             (modified: Task 3)
run_audit.py              (modified: Task 4)
README.md                   (modified: Task 5)
tests/
  test_crawler.py            (NEW: Tasks 1-2)
  test_report.py               (modified: Task 3)
```

---

### Task 1: `crawler.py` — `_extract_same_domain_links` helper

**Files:**
- Modify: `src/crawler.py`
- Create: `tests/test_crawler.py`

**Interfaces:**
- Produces: `_extract_same_domain_links(html: str, base_url: str) -> list[str]` — pure
  function, no network. Returns same-domain, fragment-stripped, non-anchor/mailto/tel,
  non-non-HTML-extension `<a href>` targets found in `html`, resolved against `base_url`.
  Consumed by `crawl_site` in Task 2.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_crawler.py
from src.crawler import _extract_same_domain_links

SAMPLE_HTML = """
<html><body>
<a href="/about">About</a>
<a href="https://example.com/pricing">Pricing</a>
<a href="https://external.com/page">External</a>
<a href="/docs/guide.pdf">PDF doc</a>
<a href="/style.css">Stylesheet</a>
<a href="#section">Anchor</a>
<a href="mailto:hi@example.com">Email</a>
<a href="/about#team">About with fragment</a>
</body></html>
"""


def test_extract_same_domain_links_filters_correctly():
    links = _extract_same_domain_links(SAMPLE_HTML, base_url="https://example.com/")

    assert "https://example.com/about" in links
    assert "https://example.com/pricing" in links
    assert not any("external.com" in link for link in links)
    assert not any(link.endswith(".pdf") for link in links)
    assert not any(link.endswith(".css") for link in links)
    assert not any("#" in link for link in links)
    assert not any(link.startswith("mailto:") for link in links)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_crawler.py -v`
Expected: FAIL with `ImportError: cannot import name '_extract_same_domain_links'`

- [ ] **Step 3: Write `_extract_same_domain_links` in `src/crawler.py`**

Add these imports at the top (alongside the existing `logging`/`requests`/
`sync_playwright` imports):

```python
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup
```

Add this constant and function (after `USER_AGENT`, before `fetch_raw_html`):

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_crawler.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/crawler.py tests/test_crawler.py
git commit -m "Add _extract_same_domain_links helper for BFS crawl expansion"
```

---

### Task 2: `crawler.py` — `crawl_site` BFS rewrite

**Files:**
- Modify: `src/crawler.py`
- Modify: `tests/test_crawler.py`

**Interfaces:**
- Consumes: `_extract_same_domain_links` from Task 1, existing `fetch_raw_html`,
  `fetch_rendered_html`, `fetch_text_url` (all unchanged).
- Produces: `crawl_site(site_cfg: dict) -> dict` — same top-level return shape as today
  (`{"domain", "pages", "robots_txt", "sitemap_xml"}`), but `pages` can now hold up to
  `site_cfg.get("max_pages", 20)` entries instead of exactly `1 + len(extra_paths)`. Each
  page entry's `"path"` key now holds the full normalized URL (was a bare path string like
  `"/about"` before this task) — nothing else in the codebase reads `page["path"]` today
  (confirmed: only `page["raw"]`/`page["rendered"]` are consumed elsewhere), so this is a
  safe, non-breaking repurposing. `run_audit.py` (Task 4) will read this field as the page's
  URL.

- [ ] **Step 1: Write the failing tests**

```python
# append to tests/test_crawler.py
from unittest.mock import patch

from src.crawler import crawl_site


def test_crawl_site_follows_links_up_to_max_pages():
    site_cfg = {"domain": "example.com", "extra_paths": [], "max_pages": 3}

    page_html = {
        "https://example.com": '<a href="https://example.com/page1">1</a><a href="https://example.com/page2">2</a>',
        "https://example.com/page1": '<a href="https://example.com/page2">2</a><a href="https://example.com/page3">3</a>',
        "https://example.com/page2": "<p>no links</p>",
    }

    def fake_raw(url, timeout=15):
        return {"text": f"raw:{url}", "status": 200, "error": None}

    def fake_rendered(url, timeout_ms=15000):
        html = page_html.get(url, "<p>fallback</p>")
        return {"text": f"rendered:{url}", "html": html, "error": None}

    with patch("src.crawler.fetch_raw_html", side_effect=fake_raw), \
         patch("src.crawler.fetch_rendered_html", side_effect=fake_rendered), \
         patch("src.crawler.fetch_text_url", return_value=None):
        result = crawl_site(site_cfg)

    assert len(result["pages"]) == 3
    visited_urls = [p["path"] for p in result["pages"]]
    assert "https://example.com" in visited_urls
    assert len(set(visited_urls)) == 3


def test_crawl_site_seeds_from_extra_paths():
    site_cfg = {"domain": "example.com", "extra_paths": ["/special"], "max_pages": 5}

    def fake_raw(url, timeout=15):
        return {"text": "raw", "status": 200, "error": None}

    def fake_rendered(url, timeout_ms=15000):
        return {"text": "rendered", "html": "<p>no links</p>", "error": None}

    with patch("src.crawler.fetch_raw_html", side_effect=fake_raw), \
         patch("src.crawler.fetch_rendered_html", side_effect=fake_rendered), \
         patch("src.crawler.fetch_text_url", return_value=None):
        result = crawl_site(site_cfg)

    visited_urls = [p["path"] for p in result["pages"]]
    assert "https://example.com/special" in visited_urls


def test_crawl_site_defaults_max_pages_when_omitted():
    site_cfg = {"domain": "example.com", "extra_paths": []}  # no max_pages key

    def fake_raw(url, timeout=15):
        return {"text": "raw", "status": 200, "error": None}

    def fake_rendered(url, timeout_ms=15000):
        return {"text": "rendered", "html": "<p>no links</p>", "error": None}

    with patch("src.crawler.fetch_raw_html", side_effect=fake_raw), \
         patch("src.crawler.fetch_rendered_html", side_effect=fake_rendered), \
         patch("src.crawler.fetch_text_url", return_value=None):
        result = crawl_site(site_cfg)

    assert len(result["pages"]) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_crawler.py -k crawl_site -v`
Expected: FAIL — the current `crawl_site` only fetches `["/"] + extra_paths` (no link
following), so `test_crawl_site_follows_links_up_to_max_pages` gets 1 page instead of 3,
and `page["path"]` is still a bare path string (`"/"`) rather than a full URL, so
`"https://example.com" in visited_urls` fails too.

- [ ] **Step 3: Replace `crawl_site` in `src/crawler.py`**

```python
def crawl_site(site_cfg: dict) -> dict:
    domain = site_cfg["domain"]
    base_url = f"https://{domain}"
    max_pages = site_cfg.get("max_pages", 20)

    seed_paths = ["/"] + list(site_cfg.get("extra_paths", []))
    seed_urls = [
        base_url if path == "/" else f"{base_url.rstrip('/')}/{path.lstrip('/')}"
        for path in seed_paths
    ]

    queue: list[str] = list(seed_urls)
    visited: set[str] = set()
    pages = []

    while queue and len(visited) < max_pages:
        url = queue.pop(0)
        normalized, _ = urldefrag(url)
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
                    if link not in visited and link not in queue:
                        queue.append(link)
        except Exception as exc:
            logger.warning("Page crawl failed for %s: %s", normalized, exc)
            pages.append({"path": normalized, "raw": {"text": "", "status": None, "error": str(exc)},
                          "rendered": {"text": "", "html": "", "error": str(exc)}})

    robots_txt = fetch_text_url(f"{base_url}/robots.txt")
    sitemap_xml = fetch_text_url(f"{base_url}/sitemap.xml")

    return {"domain": domain, "pages": pages, "robots_txt": robots_txt, "sitemap_xml": sitemap_xml}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_crawler.py -v`
Expected: PASS (all 4 tests in file)

- [ ] **Step 5: Commit**

```bash
git add src/crawler.py tests/test_crawler.py
git commit -m "Make crawl_site a breadth-first crawl following same-domain links up to max_pages"
```

---

### Task 3: `report.py` — `build_site_report` multi-page averaging

**Files:**
- Modify: `src/report.py`
- Modify: `tests/test_report.py`

**Interfaces:**
- Consumes: `score_performance`, `score_seo`, `score_ai_readiness`, `score_ui_ux`,
  `score_policy` (all unchanged, from earlier tasks/builds).
- Produces: `build_site_report(site_cfg: dict, crawl_result: dict, per_page_seo_data:
  list[dict], per_page_js_shell: list[dict], robots_result: dict, sitemap_result: dict,
  broken_links: list[dict], policy_matches: list[dict], perf_result: dict | None) -> dict`
  — signature CHANGES from the current single-page version (`seo_data: dict, broken_links:
  list[dict], ai_result: dict, policy_matches: list[dict]` → `per_page_seo_data: list[dict],
  per_page_js_shell: list[dict], robots_result: dict, sitemap_result: dict, broken_links:
  list[dict], policy_matches: list[dict]`). `run_audit.py` (Task 4) is the only caller and
  gets updated to match. Return dict gains one new key, `"pages_crawled": int`; all
  existing keys (`domain`, `display_name`, `scores`, `broken_link_count`, `seo_data`,
  `broken_links`, `ai_result`, `policy_matches`, `perf_result`) keep their existing shapes.
  `broken_links` passed in is the SITE-WIDE deduped list (already checked once per unique
  URL) — `build_site_report` filters it per-page (by that page's own `seo_data["internal_links"]`
  membership) before calling `score_seo` for each page, so a page's SEO score only reflects
  its own broken links, not every broken link found anywhere on the site.

- [ ] **Step 1: Write the failing tests**

```python
# append to tests/test_report.py
from src.report import build_site_report

FULL_SEO_DATA = {
    "title": "A", "meta_description": "d", "canonical": "https://example.com/",
    "headings": {"h1": ["H"], "h2": [], "h3": [], "h4": [], "h5": [], "h6": []},
    "og_tags": {"og:title": "x", "og:description": "y", "og:image": "z"},
    "twitter_tags": {"twitter:card": "summary"},
    "json_ld": [], "internal_links": [], "external_links": [],
    "images_missing_alt": 0, "has_viewport_meta": True, "word_count": 500,
}

NORMAL_JS_SHELL = {"is_js_shell": False, "ratio": 1.0, "raw_length": 500, "rendered_length": 500}


def test_build_site_report_averages_scores_across_multiple_pages():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    page_a = dict(FULL_SEO_DATA)
    page_b = {
        **FULL_SEO_DATA,
        "title": None,
        "headings": {"h1": [], "h2": [], "h3": [], "h4": [], "h5": [], "h6": []},
    }

    report = build_site_report(
        site_cfg, {}, [page_a, page_b], [NORMAL_JS_SHELL, NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    assert report["scores"]["seo"] == 90.0  # (100 + 80) / 2 -- page_b loses 10 for missing title, 10 for missing h1
    assert report["scores"]["ui_ux"] == 85.0  # (100 + 70) / 2 -- page_b loses 30 for zero H1s
    assert report["scores"]["ai_readiness"] == 100.0
    assert report["pages_crawled"] == 2
    assert report["seo_data"] == page_a


def test_build_site_report_is_js_shell_true_if_any_page_is_shell():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    shell_js = {"is_js_shell": True, "ratio": 0.05, "raw_length": 20, "rendered_length": 400}

    report = build_site_report(
        site_cfg, {}, [FULL_SEO_DATA, FULL_SEO_DATA], [NORMAL_JS_SHELL, shell_js],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    assert report["ai_result"]["js_shell"]["is_js_shell"] is True
    assert report["ai_result"]["js_shell"]["ratio"] == round((1.0 + 0.05) / 2, 3)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_report.py -k build_site_report -v`
Expected: FAIL with `TypeError: build_site_report() missing ... required positional argument`
(the current signature doesn't match these calls).

- [ ] **Step 3: Replace `build_site_report` in `src/report.py`**

```python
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
    for seo_data in per_page_seo_data:
        page_broken_links = [broken_by_url[u] for u in seo_data["internal_links"] if u in broken_by_url]
        seo_scores.append(score_seo(seo_data, page_broken_links))
        ui_ux_scores.append(score_ui_ux(seo_data))
    seo_score = round(sum(seo_scores) / len(seo_scores), 1) if seo_scores else 0.0
    ui_ux_score = round(sum(ui_ux_scores) / len(ui_ux_scores), 1) if ui_ux_scores else 0.0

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

    policy_score = score_policy(policy_matches, site_cfg.get("banned_terms", []))
    broken_count = sum(1 for link in broken_links if link["broken"])

    return {
        "domain": site_cfg["domain"],
        "display_name": site_cfg.get("display_name", site_cfg["domain"]),
        "scores": {
            "performance": perf_score,
            "seo": seo_score,
            "ai_readiness": ai_score,
            "ui_ux": ui_ux_score,
            "policy": policy_score,
        },
        "broken_link_count": broken_count,
        "pages_crawled": len(per_page_seo_data),
        "seo_data": per_page_seo_data[0] if per_page_seo_data else {},
        "broken_links": [link for link in broken_links if link["broken"]],
        "ai_result": ai_result,
        "policy_matches": policy_matches,
        "perf_result": perf_result,
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_report.py -v`
Expected: PASS (all tests in file)

- [ ] **Step 5: Commit**

```bash
git add src/report.py tests/test_report.py
git commit -m "Rewrite build_site_report to average scores across multiple crawled pages"
```

---

### Task 4: `run_audit.py` — multi-page orchestration

**Files:**
- Modify: `run_audit.py`

**Interfaces:**
- Consumes: `crawl_site` (Task 2, now BFS), `build_site_report` (Task 3, new signature),
  `extract_seo_data`, `check_broken_links`, `analyze_js_shell`,
  `parse_robots_for_ai_crawlers`, `validate_sitemap`, `check_banned_terms`,
  `run_performance_checks`, `run_search_console_checks` (all unchanged).
- No new functions produced — this task only rewrites `audit_one_site`'s body.

- [ ] **Step 1: Replace `audit_one_site` in `run_audit.py`**

```python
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
```

No other function in `run_audit.py` changes — `main()`'s loop, `insert_run` call, and the
summary-table printing all consume `report["scores"]`/`report["broken_link_count"]` exactly
as before, unaffected by this rewrite.

- [ ] **Step 2: Manual verification with synthetic multi-page crawl data**

```bash
python3 -c "
from unittest.mock import patch
import run_audit

site_cfg = {'domain': 'example.com', 'display_name': 'Example', 'extra_paths': [], 'banned_terms': [], 'max_pages': 2}

fake_crawl_result = {
    'domain': 'example.com',
    'pages': [
        {'path': 'https://example.com', 'raw': {'text': '<html><body>hi</body></html>', 'status': 200, 'error': None},
         'rendered': {'text': 'hi', 'html': '<html><head><title>Home</title></head><body><h1>Home</h1>hi</body></html>', 'error': None}},
        {'path': 'https://example.com/about', 'raw': {'text': '<html><body>about</body></html>', 'status': 200, 'error': None},
         'rendered': {'text': 'about', 'html': '<html><head><title>About</title></head><body><h1>About</h1>about</body></html>', 'error': None}},
    ],
    'robots_txt': None,
    'sitemap_xml': None,
}

with patch('run_audit.crawl_site', return_value=fake_crawl_result), \
     patch('run_audit.check_broken_links', return_value=[]), \
     patch('run_audit.run_performance_checks', return_value=None), \
     patch('run_audit.run_search_console_checks', return_value=None):
    report = run_audit.audit_one_site(site_cfg)

assert report is not None
assert report['pages_crawled'] == 2
print('run_audit.py multi-page orchestration OK:', report['scores'], 'pages_crawled=', report['pages_crawled'])
"
```

Expected: prints `run_audit.py multi-page orchestration OK: {...} pages_crawled= 2` with no
traceback.

- [ ] **Step 3: Commit**

```bash
git add run_audit.py
git commit -m "Update audit_one_site to loop over all crawled pages, not just the homepage"
```

---

### Task 5: README update

**Files:**
- Modify: `README.md`

**Interfaces:** None (documentation task).

- [ ] **Step 1: Add a "Site configuration" section to `README.md`**, inserted after the
  "## Running" section and before "## Tests":

```markdown

## Site configuration

Each entry in `config/sites.yaml` (and `config/sites.smoke.yaml`) supports:

| Field | Required | Default | Notes |
|---|---|---|---|
| `domain` | Yes | — | e.g. `example.com`, no scheme |
| `display_name` | Yes | — | Shown in the dashboard |
| `extra_paths` | No | `[]` | Paths always crawled as seeds, even if not linked from the homepage (e.g. `["/pricing"]`) |
| `max_pages` | No | `20` | Caps how many pages are crawled per site per run. The crawler follows same-domain links breadth-first from the homepage (plus `extra_paths` as additional seeds) until it reaches this many pages or runs out of links to follow. |
| `banned_terms` | No | `[]` | Strings that must never appear in the site's rendered text — flagged as policy violations |

Raising `max_pages` crawls more of a site per run at the cost of a longer run (each page
requires a real Playwright render) and more load on the target site.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document config/sites.yaml schema including the new max_pages field"
```

---

### Task 6: Live smoke test

**Files:**
- Modify: `config/sites.smoke.yaml` (add `max_pages: 5` so the smoke test exercises
  multi-page crawling without taking too long)

**Interfaces:** none new — this task exercises the full pipeline built in Tasks 1-5.

- [ ] **Step 1: Update `config/sites.smoke.yaml`**

```yaml
sites:
  - domain: intellifunnellabs.com
    display_name: IntelliFunnel Labs
    extra_paths: []
    max_pages: 5
    banned_terms: []
```

- [ ] **Step 2: Run the full test suite**

```bash
source venv/bin/activate
pytest -v
```

Expected: all tests pass (43 prior + new tests from Tasks 1-3 — 4 from `test_crawler.py`,
2 from `test_report.py` — 0 failures).

- [ ] **Step 3: Run a real audit against the smoke config**

```bash
python run_audit.py --sites config/sites.smoke.yaml --out reports/
```

- [ ] **Step 4: Verify multi-page crawling actually happened**

Check the log output from Step 3 for evidence of more than one page being fetched (the
`INFO` logs don't currently print per-page detail, so verify via the DB instead):

```bash
python3 -c "
import sqlite3, json
conn = sqlite3.connect('audit_history.db')
row = conn.execute(
    'SELECT result_json FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC, id DESC LIMIT 1',
    ('intellifunnellabs.com',)
).fetchone()
conn.close()
result = json.loads(row[0])
print('pages_crawled:', result.get('pages_crawled'))
assert result.get('pages_crawled', 1) >= 1
"
```

Expected: `pages_crawled` is printed and is a positive integer. If IntelliFunnel Labs'
homepage happens to have zero internal links (unlikely but possible for a single-page
site), `pages_crawled` may legitimately be `1` — that's not a bug, just note it in the
report and don't force a higher count. If it's `1` because of a crawl bug (not because the
site genuinely has no discoverable internal links), investigate and fix before proceeding
— check the actual site content to tell the difference.

- [ ] **Step 5: Inspect the generated dashboard**

```bash
open reports/dashboard.html
```

Confirm it renders without errors and shows scores for IntelliFunnel Labs.

- [ ] **Step 6: Commit `config/sites.smoke.yaml`, plus any fixes needed**

If every step above passed cleanly, this is a one-file commit:

```bash
git add config/sites.smoke.yaml
git commit -m "Set max_pages: 5 in sites.smoke.yaml for multi-page smoke testing"
```

If any step failed, diagnose against the actual error output, fix the specific module,
rerun the failing step until green, then include both the config change and the fix in one
commit:

```bash
git add -A
git commit -m "Set max_pages: 5 in sites.smoke.yaml, fix issues found in Flow C live smoke test"
```

---

## Self-Review Notes

- **Spec coverage:** config schema change (Task 5's README + implicit `.get("max_pages",
  20)` default in Task 2's crawler code — no `sites.yaml` edits needed since the field is
  optional with a code-level default), crawler BFS (Tasks 1-2), scoring aggregation (Task
  3), orchestration (Task 4), documentation (Task 5), live verification (Task 6) all map to
  the design spec's sections.
- **Backward compatibility checked:** `crawl_site`'s return shape is unchanged except
  `page["path"]` now holding a full URL instead of a bare path — verified no other code
  reads that field today. `build_site_report`'s signature changes (the one intentional
  breaking change in this plan), but it has exactly one caller (`run_audit.py`, updated in
  the same plan) and no existing tests assumed the old signature (`tests/test_report.py`
  only tested `score_ai_readiness` before this plan).
- **Dashboard compatibility explicitly preserved:** the `ai_result.js_shell.ratio` key-name
  preservation (not renamed to `avg_ratio`) is called out in both the Global Constraints
  and inline in Task 3's code, since it's the one place a natural-seeming rename would have
  silently broken the already-shipped, unmodified `templates/dashboard.html.j2`.
- **No placeholders:** every code block is complete, runnable code.
