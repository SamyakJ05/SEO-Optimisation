# seo-audit-tool (Flow A) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a free, self-hosted SEO/site-health audit tool (`seo-audit-tool/`) that crawls 9 owned domains, runs technical SEO / AI-crawler-readability / performance / Search Console / brand-policy checks, stores history in SQLite, and renders a self-contained HTML dashboard.

**Architecture:** Layered pipeline — `crawler.py` fetches raw+rendered HTML per site, pure-logic modules (`seo_checks.py`, `ai_readiness.py`, `policy_checks.py`) analyze it, `performance.py`/`search_console.py` call external APIs (gracefully skipped if unconfigured), `report.py` scores each category and renders the dashboard from `db.py` history, `run_audit.py` is the CLI entrypoint.

**Tech Stack:** Python 3.11+, `requests`, `beautifulsoup4` + `lxml`, `playwright` (sync API), `PyYAML`, `Jinja2`, `google-api-python-client`, stdlib `sqlite3`, `pytest`.

## Global Constraints

- Runs entirely on free tools/APIs — no paid dependency added in this pass.
- Every per-site and per-check operation is isolated in try/except — one bad site/link/credential never aborts the run.
- `PAGESPEED_API_KEY` unset → skip PSI calls, log one warning, mark Performance category `N/A` (excluded from that category's score, not scored as 0).
- Missing `credentials.json` or unverified GSC property → skip that domain's GSC data, log warning, mark `N/A`, never fail the run.
- `.gitignore` must exclude `credentials.json`, `token.json`, `.env`, `*.db`.
- All bash/python/pytest commands in every task run from the project root (the repo/worktree
  root — Task 1 landed the project flat here rather than in a nested `seo-audit-tool/`
  subfolder; this was a deviation from the file structure below, confirmed acceptable by the
  human partner since this repo exists solely to hold this tool) with the project venv
  activated (`source venv/bin/activate`) — the venv and all dependencies (including
  `playwright install chromium`) are created once in Task 1 and persist on disk for every
  later task in this worktree.
- 9 sites in `config/sites.yaml`: intellifunnellabs.com, intellifunnel.io, reachgrid-networks.com, reboundq.com, summitvertex.com, retainiq.cloud, techshorts.io, piccolomind.com, samyak.space.
- Spec: `docs/superpowers/specs/2026-08-08-seo-audit-tool-design.md`.

---

## File Structure

```
seo-audit-tool/
  README.md
  requirements.txt
  pytest.ini
  .gitignore
  config/
    sites.yaml
    sites.smoke.yaml        # single-site config used only for this build's smoke test
  src/
    __init__.py
    crawler.py
    seo_checks.py
    ai_readiness.py
    performance.py
    search_console.py
    policy_checks.py
    db.py
    report.py
  templates/
    dashboard.html.j2
  tests/
    fixtures/
      clean_page.html
      broken_schema_page.html
      js_shell_rendered.html
    test_seo_checks.py
    test_ai_readiness.py
  run_audit.py
```

---

### Task 1: Project scaffolding

**Files:**
- Create: `seo-audit-tool/.gitignore`
- Create: `seo-audit-tool/requirements.txt`
- Create: `seo-audit-tool/pytest.ini`
- Create: `seo-audit-tool/config/sites.yaml`
- Create: `seo-audit-tool/config/sites.smoke.yaml`
- Create: `seo-audit-tool/src/__init__.py`

**Interfaces:**
- Produces: `config/sites.yaml` schema — list under key `sites`, each entry `{domain: str, display_name: str, extra_paths: list[str], banned_terms: list[str]}`. Every later task that loads site config uses this exact shape.

- [ ] **Step 1: Create directories**

```bash
mkdir -p seo-audit-tool/config seo-audit-tool/src seo-audit-tool/templates seo-audit-tool/tests/fixtures
```

- [ ] **Step 2: Write `.gitignore`**

```
credentials.json
token.json
.env
*.db
venv/
__pycache__/
*.pyc
reports/
.pytest_cache/
```

- [ ] **Step 3: Write `requirements.txt`**

```
requests==2.32.3
beautifulsoup4==4.12.3
lxml==5.3.0
playwright==1.47.0
PyYAML==6.0.2
Jinja2==3.1.4
google-api-python-client==2.149.0
google-auth-httplib2==0.2.0
google-auth-oauthlib==1.2.1
pytest==8.3.3
pytest-mock==3.14.0
```

- [ ] **Step 4: Write `pytest.ini`**

```ini
[pytest]
pythonpath = .
testpaths = tests
```

- [ ] **Step 5: Write `config/sites.yaml`**

```yaml
sites:
  - domain: intellifunnellabs.com
    display_name: IntelliFunnel Labs
    extra_paths: []
    banned_terms: []
  - domain: intellifunnel.io
    display_name: IntelliFunnel
    extra_paths: []
    banned_terms: []
  - domain: reachgrid-networks.com
    display_name: ReachGrid Networks
    extra_paths: []
    banned_terms: []
  - domain: reboundq.com
    display_name: ReboundQ
    extra_paths: []
    banned_terms: []
  - domain: summitvertex.com
    display_name: SummitVertex
    extra_paths: []
    banned_terms: []
  - domain: retainiq.cloud
    display_name: RetainIQ
    extra_paths: []
    banned_terms: []
  - domain: techshorts.io
    display_name: TechShorts
    extra_paths: []
    banned_terms: []
  - domain: piccolomind.com
    display_name: PiccoloMind
    extra_paths: []
    banned_terms: []
  - domain: samyak.space
    display_name: Samyak Space
    extra_paths: []
    banned_terms: []
```

- [ ] **Step 6: Write `config/sites.smoke.yaml`** (used only for this build's live smoke test — Task 16)

```yaml
sites:
  - domain: intellifunnellabs.com
    display_name: IntelliFunnel Labs
    extra_paths: []
    banned_terms: []
```

- [ ] **Step 7: Create `src/__init__.py`** (empty file, makes `src` a package)

```python
```

- [ ] **Step 8: Create venv and install all dependencies** (every later task in this plan
  assumes this venv exists and is activated — see Global Constraints)

```bash
cd seo-audit-tool
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

- [ ] **Step 9: Verify the install**

```bash
python3 -c "import requests, bs4, lxml, playwright, yaml, jinja2, googleapiclient; print('deps OK')"
```

Expected: prints `deps OK` with no `ModuleNotFoundError`.

- [ ] **Step 10: Commit** (venv/ itself is gitignored, only source files are committed)

```bash
git add .gitignore requirements.txt pytest.ini config/sites.yaml config/sites.smoke.yaml src/__init__.py
git commit -m "Scaffold seo-audit-tool project structure"
```

---

### Task 2: `seo_checks.py` — pure page-data extraction

**Files:**
- Create: `src/seo_checks.py`
- Create: `tests/fixtures/clean_page.html`
- Create: `tests/fixtures/broken_schema_page.html`
- Test: `tests/test_seo_checks.py`

**Interfaces:**
- Produces: `extract_seo_data(html: str, base_url: str) -> dict` with keys `title`, `meta_description`, `canonical`, `headings` (dict `h1`..`h6` -> list[str]), `og_tags` (dict), `twitter_tags` (dict), `json_ld` (list of `{"raw": str, "parsed": dict|None, "error": str|None}`), `internal_links` (list[str]), `external_links` (list[str]), `images_missing_alt` (int), `has_viewport_meta` (bool), `word_count` (int).
- Consumes: nothing (pure function, no earlier task).

- [ ] **Step 1: Write fixture `tests/fixtures/clean_page.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Clean Page Example</title>
  <meta name="description" content="A clean example page for testing.">
  <link rel="canonical" href="https://example.com/clean-page">
  <meta property="og:title" content="Clean Page Example">
  <meta property="og:description" content="A clean example page.">
  <meta name="twitter:card" content="summary">
  <script type="application/ld+json">
  {"@context": "https://schema.org", "@type": "WebPage", "name": "Clean Page Example"}
  </script>
</head>
<body>
  <h1>Main Heading</h1>
  <h2>Sub Heading One</h2>
  <h2>Sub Heading Two</h2>
  <h3>Detail Heading</h3>
  <p>This is a paragraph of visible body text used to pad out the word count for testing purposes so that it clears any minimum floor a checker might apply during analysis.</p>
  <img src="/images/hero.jpg" alt="Hero image">
  <img src="/images/icon.png">
  <a href="/about">About</a>
  <a href="/contact">Contact</a>
  <a href="https://external-example.org/page">External Link</a>
</body>
</html>
```

- [ ] **Step 2: Write fixture `tests/fixtures/broken_schema_page.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Broken Schema Page</title>
  <meta name="description" content="Page with invalid JSON-LD.">
  <script type="application/ld+json">
  {"@context": "https://schema.org", "@type": "WebPage", "name": "Missing closing brace"
  </script>
</head>
<body>
  <h1>Broken Schema Page</h1>
  <p>Short body text.</p>
</body>
</html>
```

- [ ] **Step 3: Write the failing test**

```python
# tests/test_seo_checks.py
import json
from pathlib import Path
from src.seo_checks import extract_seo_data

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name):
    return (FIXTURES / name).read_text()


def test_extract_seo_data_clean_page():
    html = load_fixture("clean_page.html")
    result = extract_seo_data(html, base_url="https://example.com/clean-page")

    assert result["title"] == "Clean Page Example"
    assert result["meta_description"] == "A clean example page for testing."
    assert result["canonical"] == "https://example.com/clean-page"
    assert result["headings"]["h1"] == ["Main Heading"]
    assert result["headings"]["h2"] == ["Sub Heading One", "Sub Heading Two"]
    assert result["headings"]["h3"] == ["Detail Heading"]
    assert result["og_tags"]["og:title"] == "Clean Page Example"
    assert result["twitter_tags"]["twitter:card"] == "summary"
    assert len(result["json_ld"]) == 1
    assert result["json_ld"][0]["error"] is None
    assert result["json_ld"][0]["parsed"]["@type"] == "WebPage"
    assert result["internal_links"] == ["https://example.com/about", "https://example.com/contact"]
    assert result["external_links"] == ["https://external-example.org/page"]
    assert result["images_missing_alt"] == 1
    assert result["has_viewport_meta"] is True
    assert result["word_count"] > 10


def test_extract_seo_data_flags_broken_json_ld():
    html = load_fixture("broken_schema_page.html")
    result = extract_seo_data(html, base_url="https://example.com/broken")

    assert len(result["json_ld"]) == 1
    assert result["json_ld"][0]["parsed"] is None
    assert result["json_ld"][0]["error"] is not None
    assert result["has_viewport_meta"] is False
```

- [ ] **Step 4: Run test to verify it fails**

Run: `pytest tests/test_seo_checks.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.seo_checks'`

- [ ] **Step 5: Write `src/seo_checks.py`**

```python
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
```

- [ ] **Step 6: Run test to verify it passes**

Run: `pytest tests/test_seo_checks.py -v`
Expected: PASS (2 tests)

- [ ] **Step 7: Commit**

```bash
git add src/seo_checks.py tests/fixtures/clean_page.html tests/fixtures/broken_schema_page.html tests/test_seo_checks.py
git commit -m "Add seo_checks.py extraction logic with tests"
```

---

### Task 3: `seo_checks.check_broken_links` — mocked network test

**Files:**
- Modify: `tests/test_seo_checks.py`

**Interfaces:**
- Consumes: `check_broken_links(links: list[str], session=None, timeout: int = 15) -> list[dict]` from Task 2.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_seo_checks.py
from unittest.mock import MagicMock
from src.seo_checks import check_broken_links


def test_check_broken_links_mixed_results():
    session = MagicMock()

    ok_response = MagicMock(status_code=200)
    broken_response = MagicMock(status_code=404)

    def head_side_effect(url, timeout, allow_redirects):
        if url == "https://example.com/ok":
            return ok_response
        return broken_response

    session.head.side_effect = head_side_effect

    results = check_broken_links(
        ["https://example.com/ok", "https://example.com/missing"], session=session
    )

    assert results[0] == {"url": "https://example.com/ok", "status": 200, "broken": False, "error": None}
    assert results[1]["status"] == 404
    assert results[1]["broken"] is True
```

- [ ] **Step 2: Run test to verify it fails or passes**

Run: `pytest tests/test_seo_checks.py::test_check_broken_links_mixed_results -v`
Expected: PASS immediately (implementation already exists from Task 2) — this step confirms the existing implementation handles mocked sessions correctly. If it fails, fix `check_broken_links` in `src/seo_checks.py` to match the interface above, then rerun.

- [ ] **Step 3: Commit**

```bash
git add tests/test_seo_checks.py
git commit -m "Add mocked broken-link test coverage"
```

---

### Task 4: `ai_readiness.py` — JS-shell detection

**Files:**
- Create: `src/ai_readiness.py`
- Create: `tests/fixtures/js_shell_rendered.html`
- Test: `tests/test_ai_readiness.py`

**Interfaces:**
- Produces: `analyze_js_shell(raw_text: str, rendered_text: str, min_ratio: float = 0.10, min_floor: int = 200) -> dict` with keys `raw_length`, `rendered_length`, `ratio`, `is_js_shell`.

- [ ] **Step 1: Write fixture `tests/fixtures/js_shell_rendered.html`**

```html
<!DOCTYPE html>
<html>
<head><title>JS Shell Example</title></head>
<body>
  <div id="root">
    <h1>Welcome to our product</h1>
    <p>This content only appears after JavaScript executes and hydrates the root div with the real page copy, navigation, and marketing text that a non-JS crawler would never see because the raw HTML response only contains an empty root container and a script tag reference.</p>
    <p>Additional paragraph to make sure the rendered text is meaningfully longer than the raw fetch, which only ever returns the empty shell markup below this fixture's body in the raw-text test constant.</p>
  </div>
</body>
</html>
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_ai_readiness.py
from pathlib import Path
from bs4 import BeautifulSoup
from src.ai_readiness import analyze_js_shell, parse_robots_for_ai_crawlers, validate_sitemap

FIXTURES = Path(__file__).parent / "fixtures"

RAW_SHELL_HTML = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'


def test_analyze_js_shell_flags_shell_page():
    rendered_html = (FIXTURES / "js_shell_rendered.html").read_text()
    rendered_text = BeautifulSoup(rendered_html, "lxml").find("body").get_text(strip=True)
    raw_text = BeautifulSoup(RAW_SHELL_HTML, "lxml").find("body").get_text(strip=True)

    result = analyze_js_shell(raw_text, rendered_text)

    assert result["is_js_shell"] is True
    assert result["raw_length"] < result["rendered_length"]
    assert result["ratio"] < 0.10


def test_analyze_js_shell_passes_normal_page():
    rendered_text = "Full page content that is present in both raw and rendered versions of this page."
    raw_text = rendered_text

    result = analyze_js_shell(raw_text, rendered_text)

    assert result["is_js_shell"] is False
    assert result["ratio"] == 1.0
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_ai_readiness.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.ai_readiness'`

- [ ] **Step 4: Write `src/ai_readiness.py`** (this task implements only `analyze_js_shell`; `parse_robots_for_ai_crawlers` and `validate_sitemap` are added in Tasks 5–6 in the same file)

```python
"""AI-crawler readability checks: JS-shell detection, robots.txt parsing, sitemap validation."""


def analyze_js_shell(raw_text: str, rendered_text: str, min_ratio: float = 0.10, min_floor: int = 200) -> dict:
    raw_length = len(raw_text)
    rendered_length = len(rendered_text)
    ratio = (raw_length / rendered_length) if rendered_length else 1.0
    is_js_shell = raw_length < min_floor or ratio < min_ratio
    return {
        "raw_length": raw_length,
        "rendered_length": rendered_length,
        "ratio": ratio,
        "is_js_shell": is_js_shell,
    }
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_ai_readiness.py -v`
Expected: PASS (2 tests; the other two tests in the file will still fail — that's expected until Tasks 5–6)

- [ ] **Step 6: Commit**

```bash
git add src/ai_readiness.py tests/fixtures/js_shell_rendered.html tests/test_ai_readiness.py
git commit -m "Add JS-shell detection to ai_readiness.py"
```

---

### Task 5: `ai_readiness.py` — robots.txt AI-crawler parsing

**Files:**
- Modify: `src/ai_readiness.py`
- Modify: `tests/test_ai_readiness.py`

**Interfaces:**
- Produces: `parse_robots_for_ai_crawlers(robots_txt: str) -> dict` mapping each of `GPTBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`, `CCBot`, `OAI-SearchBot` to one of `"allowed"`, `"disallowed"`, `"unmentioned"`.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_ai_readiness.py

ROBOTS_TXT = """
User-agent: GPTBot
Disallow: /

User-agent: ClaudeBot
Allow: /

User-agent: *
Disallow: /private/
"""


def test_parse_robots_for_ai_crawlers():
    result = parse_robots_for_ai_crawlers(ROBOTS_TXT)

    assert result["GPTBot"] == "disallowed"
    assert result["ClaudeBot"] == "allowed"
    assert result["PerplexityBot"] == "unmentioned"
    assert result["Google-Extended"] == "unmentioned"
    assert result["CCBot"] == "unmentioned"
    assert result["OAI-SearchBot"] == "unmentioned"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai_readiness.py::test_parse_robots_for_ai_crawlers -v`
Expected: FAIL with `NameError: name 'parse_robots_for_ai_crawlers' is not defined`

- [ ] **Step 3: Append to `src/ai_readiness.py`**

```python
AI_CRAWLER_USER_AGENTS = [
    "GPTBot",
    "ClaudeBot",
    "PerplexityBot",
    "Google-Extended",
    "CCBot",
    "OAI-SearchBot",
]


def _parse_robots_blocks(robots_txt: str) -> dict:
    """Return {user_agent_lower: [(directive, path), ...]} from raw robots.txt text."""
    blocks: dict[str, list] = {}
    current_agents: list[str] = []
    for line in robots_txt.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, _, value = line.partition(":")
        field = field.strip().lower()
        value = value.strip()
        if field == "user-agent":
            agent = value.lower()
            if current_agents and blocks.get(current_agents[0]) == []:
                pass
            current_agents = [agent]
            blocks.setdefault(agent, [])
        elif field in ("disallow", "allow") and current_agents:
            for agent in current_agents:
                blocks[agent].append((field, value))
        else:
            continue
    return blocks


def parse_robots_for_ai_crawlers(robots_txt: str) -> dict:
    blocks = _parse_robots_blocks(robots_txt)
    result = {}
    for ua in AI_CRAWLER_USER_AGENTS:
        key = ua.lower()
        if key not in blocks:
            result[ua] = "unmentioned"
            continue
        directives = blocks[key]
        blocks_everything = any(d == "disallow" and path in ("/", "") for d, path in directives)
        result[ua] = "disallowed" if blocks_everything else "allowed"
    return result
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ai_readiness.py::test_parse_robots_for_ai_crawlers -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/ai_readiness.py tests/test_ai_readiness.py
git commit -m "Add robots.txt AI-crawler parsing to ai_readiness.py"
```

---

### Task 6: `ai_readiness.py` — sitemap validation

**Files:**
- Modify: `src/ai_readiness.py`
- Modify: `tests/test_ai_readiness.py`

**Interfaces:**
- Produces: `validate_sitemap(sitemap_xml: str) -> dict` with keys `valid` (bool), `url_count` (int), `error` (str|None).

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_ai_readiness.py

VALID_SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/</loc></url>
  <url><loc>https://example.com/about</loc></url>
</urlset>"""

INVALID_SITEMAP = "<urlset><url><loc>https://example.com/</loc></urlset>"


def test_validate_sitemap_valid():
    result = validate_sitemap(VALID_SITEMAP)
    assert result["valid"] is True
    assert result["url_count"] == 2
    assert result["error"] is None


def test_validate_sitemap_invalid():
    result = validate_sitemap(INVALID_SITEMAP)
    assert result["valid"] is False
    assert result["url_count"] == 0
    assert result["error"] is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai_readiness.py -k validate_sitemap -v`
Expected: FAIL with `NameError: name 'validate_sitemap' is not defined`

- [ ] **Step 3: Append to `src/ai_readiness.py`**

```python
import xml.etree.ElementTree as ET


def validate_sitemap(sitemap_xml: str) -> dict:
    try:
        root = ET.fromstring(sitemap_xml)
    except ET.ParseError as exc:
        return {"valid": False, "url_count": 0, "error": str(exc)}

    url_count = sum(1 for el in root.iter() if el.tag.endswith("}loc") or el.tag == "loc")
    return {"valid": True, "url_count": url_count, "error": None}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ai_readiness.py -v`
Expected: PASS (all tests in file, 6 total)

- [ ] **Step 5: Commit**

```bash
git add src/ai_readiness.py tests/test_ai_readiness.py
git commit -m "Add sitemap validation to ai_readiness.py"
```

---

### Task 7: `policy_checks.py` — banned-term scanning

**Files:**
- Create: `src/policy_checks.py`
- Test: append to `tests/test_seo_checks.py` (kept with the other pure-logic tests; no fixture needed — inline strings)

**Interfaces:**
- Produces: `check_banned_terms(rendered_text: str, banned_terms: list[str], context_chars: int = 50) -> list[dict]` — each match is `{"term": str, "index": int, "context": str}`.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_seo_checks.py
from src.policy_checks import check_banned_terms


def test_check_banned_terms_finds_exact_matches():
    text = "Our platform integrates with LegacyBrandX for seamless workflows."
    matches = check_banned_terms(text, ["LegacyBrandX"])

    assert len(matches) == 1
    assert matches[0]["term"] == "LegacyBrandX"
    assert "LegacyBrandX" in matches[0]["context"]


def test_check_banned_terms_no_matches():
    text = "Nothing objectionable here."
    matches = check_banned_terms(text, ["LegacyBrandX"])
    assert matches == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_seo_checks.py -k banned_terms -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.policy_checks'`

- [ ] **Step 3: Write `src/policy_checks.py`**

```python
"""Brand/ecosystem-linkage compliance: scan rendered text for banned terms."""


def check_banned_terms(rendered_text: str, banned_terms: list[str], context_chars: int = 50) -> list[dict]:
    matches = []
    for term in banned_terms:
        start = 0
        while True:
            index = rendered_text.find(term, start)
            if index == -1:
                break
            ctx_start = max(0, index - context_chars)
            ctx_end = min(len(rendered_text), index + len(term) + context_chars)
            matches.append({
                "term": term,
                "index": index,
                "context": rendered_text[ctx_start:ctx_end],
            })
            start = index + len(term)
    return matches
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_seo_checks.py -v`
Expected: PASS (all tests in file)

- [ ] **Step 5: Commit**

```bash
git add src/policy_checks.py tests/test_seo_checks.py
git commit -m "Add policy_checks.py banned-term scanning with tests"
```

---

### Task 8: `db.py` — SQLite history storage

**Files:**
- Create: `src/db.py`

**Interfaces:**
- Produces: `init_db(db_path: str) -> None`, `insert_run(db_path: str, domain: str, run_timestamp: str, performance_score: float | None, seo_score: float, ai_readiness_score: float, broken_link_count: int, result_json: str) -> int`, `get_history(db_path: str, domain: str, limit: int = 12) -> list[dict]` (each dict has `run_timestamp`, `performance_score`, `seo_score`, `ai_readiness_score`, `broken_link_count`, ordered oldest→newest).

- [ ] **Step 1: Write `src/db.py`**

```python
"""SQLite persistence for audit run history."""
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    run_timestamp TEXT NOT NULL,
    performance_score REAL,
    seo_score REAL NOT NULL,
    ai_readiness_score REAL NOT NULL,
    broken_link_count INTEGER NOT NULL,
    result_json TEXT NOT NULL
);
"""


def init_db(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def insert_run(
    db_path: str,
    domain: str,
    run_timestamp: str,
    performance_score,
    seo_score: float,
    ai_readiness_score: float,
    broken_link_count: int,
    result_json: str,
) -> int:
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.execute(
            """INSERT INTO audit_runs
               (domain, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (domain, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_history(db_path: str, domain: str, limit: int = 12) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """SELECT run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count
               FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC LIMIT ?""",
            (domain, limit),
        ).fetchall()
    finally:
        conn.close()
    return [dict(row) for row in reversed(rows)]
```

- [ ] **Step 2: Manual verification**

```bash
python3 -c "
from src.db import init_db, insert_run, get_history
import tempfile, os

path = tempfile.mktemp(suffix='.db')
init_db(path)
insert_run(path, 'example.com', '2026-08-08T00:00:00', 85.0, 90.0, 100.0, 2, '{}')
insert_run(path, 'example.com', '2026-08-09T00:00:00', None, 92.0, 100.0, 1, '{}')
history = get_history(path, 'example.com')
assert len(history) == 2
assert history[0]['run_timestamp'] == '2026-08-08T00:00:00'
assert history[1]['performance_score'] is None
print('db.py OK:', history)
os.remove(path)
"
```

Expected: prints `db.py OK: [...]` with no assertion errors.

- [ ] **Step 3: Commit**

```bash
git add src/db.py
git commit -m "Add db.py SQLite history storage"
```

---

### Task 9: `crawler.py` — raw + rendered fetching

**Files:**
- Create: `src/crawler.py`

**Interfaces:**
- Produces: `fetch_raw_html(url: str, timeout: int = 15) -> dict` (`{"text": str, "status": int|None, "error": str|None}`), `fetch_rendered_html(url: str, timeout_ms: int = 15000) -> dict` (`{"text": str, "html": str, "error": str|None}`), `fetch_text_url(url: str, timeout: int = 15) -> str | None`, `crawl_site(site_cfg: dict) -> dict` (`{"domain": str, "pages": [{"path": str, "raw": dict, "rendered": dict}], "robots_txt": str|None, "sitemap_xml": str|None}`). `site_cfg` is one entry from `config/sites.yaml` (Task 1 schema).

- [ ] **Step 1: Write `src/crawler.py`**

```python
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
```

- [ ] **Step 2: Manual verification against a stable public site** (not a user domain — avoids load on real sites during dev)

```bash
python3 -c "
from src.crawler import crawl_site
result = crawl_site({'domain': 'example.com', 'extra_paths': []})
assert result['domain'] == 'example.com'
assert len(result['pages']) == 1
page = result['pages'][0]
assert page['raw']['status'] == 200
assert 'Example Domain' in page['rendered']['text']
print('crawler.py OK')
"
```

Expected: prints `crawler.py OK`. Uses the venv+chromium installed in Task 1.

- [ ] **Step 3: Commit**

```bash
git add src/crawler.py
git commit -m "Add crawler.py raw and rendered HTML fetching"
```

---

### Task 10: `performance.py` — PageSpeed Insights wrapper

**Files:**
- Create: `src/performance.py`

**Interfaces:**
- Produces: `run_performance_checks(url: str, api_key: str | None) -> dict | None`. Returns `None` (caller treats as N/A) when `api_key` is falsy. Otherwise returns `{"mobile": {...}, "desktop": {...}}` where each strategy dict has `performance_score`, `seo_score`, `accessibility_score`, `best_practices_score` (0-100 floats), `lcp_ms`, `cls`, `tbt_ms`, `ttfb_ms`.

- [ ] **Step 1: Write `src/performance.py`**

```python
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
```

- [ ] **Step 2: Manual verification of the graceful-skip path** (no network call, no API key needed)

```bash
python3 -c "
from src.performance import run_performance_checks
result = run_performance_checks('https://example.com', api_key=None)
assert result is None
print('performance.py OK: skip path returns None')
"
```

Expected: prints `performance.py OK: skip path returns None`.

- [ ] **Step 3: Commit**

```bash
git add src/performance.py
git commit -m "Add performance.py PageSpeed Insights wrapper with graceful skip"
```

---

### Task 11: `search_console.py` — GSC OAuth wrapper

**Files:**
- Create: `src/search_console.py`

**Interfaces:**
- Produces: `run_search_console_checks(domain: str, credentials_path: str = "credentials.json", token_path: str = "token.json") -> dict | None`. Returns `None` when `credentials_path` doesn't exist, or when the domain property isn't found/verified. Otherwise returns `{"clicks": int, "impressions": int, "avg_ctr": float, "avg_position": float, "top_queries": list[dict], "sitemap_status": list[dict]}`.

- [ ] **Step 1: Write `src/search_console.py`**

```python
"""Google Search Console API wrapper. Gracefully skips if unconfigured or unverified."""
import datetime
import logging
import os

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


def _get_credentials(credentials_path: str, token_path: str):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as f:
            f.write(creds.to_json())
    return creds


def run_search_console_checks(
    domain: str, credentials_path: str = "credentials.json", token_path: str = "token.json"
) -> dict | None:
    if not os.path.exists(credentials_path):
        logger.warning("credentials.json not found — skipping Search Console checks for %s", domain)
        return None

    try:
        from googleapiclient.discovery import build

        creds = _get_credentials(credentials_path, token_path)
        service = build("searchconsole", "v1", credentials=creds)
        site_url = f"sc-domain:{domain}"

        end_date = datetime.date.today()
        start_date = end_date - datetime.timedelta(days=90)

        response = service.searchanalytics().query(
            siteUrl=site_url,
            body={
                "startDate": start_date.isoformat(),
                "endDate": end_date.isoformat(),
                "dimensions": ["query"],
                "rowLimit": 20,
            },
        ).execute()

        rows = response.get("rows", [])
        total_clicks = sum(r.get("clicks", 0) for r in rows)
        total_impressions = sum(r.get("impressions", 0) for r in rows)
        avg_ctr = (total_clicks / total_impressions) if total_impressions else 0.0
        avg_position = (sum(r.get("position", 0) for r in rows) / len(rows)) if rows else 0.0

        top_queries = [
            {"query": r["keys"][0], "clicks": r.get("clicks", 0), "impressions": r.get("impressions", 0),
             "ctr": r.get("ctr", 0.0), "position": r.get("position", 0.0)}
            for r in rows
        ]

        sitemaps_response = service.sitemaps().list(siteUrl=site_url).execute()
        sitemap_status = [
            {"path": s.get("path"), "lastDownloaded": s.get("lastDownloaded")}
            for s in sitemaps_response.get("sitemap", [])
        ]

        return {
            "clicks": total_clicks,
            "impressions": total_impressions,
            "avg_ctr": avg_ctr,
            "avg_position": avg_position,
            "top_queries": top_queries,
            "sitemap_status": sitemap_status,
        }
    except Exception as exc:
        logger.warning("Search Console check failed for %s: %s", domain, exc)
        return None
```

- [ ] **Step 2: Manual verification of the graceful-skip path** (no credentials.json present, no network call)

```bash
python3 -c "
from src.search_console import run_search_console_checks
result = run_search_console_checks('example.com', credentials_path='/nonexistent/credentials.json')
assert result is None
print('search_console.py OK: skip path returns None')
"
```

Expected: prints `search_console.py OK: skip path returns None`.

- [ ] **Step 3: Commit**

```bash
git add src/search_console.py
git commit -m "Add search_console.py GSC wrapper with graceful skip"
```

---

### Task 12: `report.py` — per-category scoring

**Files:**
- Create: `src/report.py`

**Interfaces:**
- Consumes: `extract_seo_data` result (Task 2), `check_broken_links` result (Task 2), `analyze_js_shell`/`parse_robots_for_ai_crawlers`/`validate_sitemap` results (Tasks 4–6), `check_banned_terms` result (Task 7), `run_performance_checks` result (Task 10, may be `None`).
- Produces: `score_performance(perf_result: dict | None) -> float | None`, `score_seo(seo_data: dict, broken_links: list[dict]) -> float`, `score_ai_readiness(js_shell_result: dict, robots_result: dict, sitemap_result: dict) -> float`, `score_ui_ux(seo_data: dict) -> float`, `score_policy(banned_term_matches: list[dict], banned_terms_configured: list[str]) -> float`, `build_site_report(site_cfg, crawl_result, seo_data, broken_links, ai_result, policy_matches, perf_result) -> dict`.

- [ ] **Step 1: Write `src/report.py`**

```python
"""Per-category scoring (0-100) and site report aggregation."""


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
    elif sitemap_result["url_count"] == 0:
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


def build_site_report(
    site_cfg: dict,
    crawl_result: dict,
    seo_data: dict,
    broken_links: list[dict],
    ai_result: dict,
    policy_matches: list[dict],
    perf_result: dict | None,
) -> dict:
    perf_score = score_performance(perf_result)
    seo_score = score_seo(seo_data, broken_links)
    ai_score = score_ai_readiness(ai_result["js_shell"], ai_result["robots"], ai_result["sitemap"])
    ui_ux_score = score_ui_ux(seo_data)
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
        "seo_data": seo_data,
        "broken_links": [link for link in broken_links if link["broken"]],
        "ai_result": ai_result,
        "policy_matches": policy_matches,
        "perf_result": perf_result,
    }
```

- [ ] **Step 2: Manual verification with synthetic data**

```bash
python3 -c "
from src.report import build_site_report

site_cfg = {'domain': 'example.com', 'display_name': 'Example', 'banned_terms': []}
seo_data = {
    'title': 'Example', 'meta_description': 'desc', 'canonical': 'https://example.com',
    'headings': {'h1': ['Main'], 'h2': [], 'h3': [], 'h4': [], 'h5': [], 'h6': []},
    'og_tags': {'og:title': 'x', 'og:description': 'y', 'og:image': 'z'},
    'twitter_tags': {'twitter:card': 'summary'},
    'json_ld': [], 'internal_links': [], 'external_links': [],
    'images_missing_alt': 0, 'has_viewport_meta': True, 'word_count': 500,
}
ai_result = {
    'js_shell': {'is_js_shell': False, 'raw_length': 500, 'rendered_length': 500, 'ratio': 1.0},
    'robots': {'GPTBot': 'unmentioned', 'ClaudeBot': 'unmentioned', 'PerplexityBot': 'unmentioned',
               'Google-Extended': 'unmentioned', 'CCBot': 'unmentioned', 'OAI-SearchBot': 'unmentioned'},
    'sitemap': {'valid': True, 'url_count': 5, 'error': None},
}
report = build_site_report(site_cfg, {}, seo_data, [], ai_result, [], None)
assert report['scores']['seo'] == 100.0
assert report['scores']['performance'] is None
print('report.py OK:', report['scores'])
"
```

Expected: prints `report.py OK: {'performance': None, 'seo': 100.0, ...}`.

- [ ] **Step 3: Commit**

```bash
git add src/report.py
git commit -m "Add report.py per-category scoring"
```

---

### Task 13: `templates/dashboard.html.j2` + `report.render_dashboard`

**Files:**
- Create: `templates/dashboard.html.j2`
- Modify: `src/report.py`

**Interfaces:**
- Consumes: `get_history` from `src/db.py` (Task 8), `build_site_report` output list (Task 12).
- Produces: `render_dashboard(site_reports: list[dict], db_path: str, template_path: str, output_path: str) -> None` — writes a self-contained HTML file to `output_path`.

- [ ] **Step 1: Write `templates/dashboard.html.j2`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>SEO Audit Dashboard</title>
<style>
  body { font-family: -apple-system, sans-serif; margin: 0; padding: 24px; background: #f5f5f7; color: #1d1d1f; }
  h1 { margin-bottom: 24px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
  .card { background: #fff; border-radius: 12px; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  .card h2 { margin: 0 0 12px; font-size: 16px; }
  .score-row { display: flex; justify-content: space-between; padding: 4px 0; font-size: 14px; }
  .badge { padding: 2px 8px; border-radius: 6px; font-weight: 600; font-size: 13px; }
  .green { background: #d1f4dc; color: #0a6b2d; }
  .amber { background: #fff0c2; color: #8a5a00; }
  .red { background: #fdd; color: #a3121a; }
  .na { background: #e5e5ea; color: #6e6e73; }
  .issues { margin-top: 32px; }
  .issue { background: #fff; border-left: 4px solid #a3121a; padding: 8px 12px; margin-bottom: 8px; border-radius: 4px; font-size: 14px; }
  .trend { margin-top: 8px; }
</style>
</head>
<body>
<h1>SEO Audit Dashboard</h1>
<p>Generated: {{ generated_at }}</p>

<div class="grid">
{% for site in site_reports %}
  <div class="card">
    <h2>{{ site.display_name }} <small>({{ site.domain }})</small></h2>
    {% for category, value in site.scores.items() %}
      <div class="score-row">
        <span>{{ category | replace('_', ' ') | title }}</span>
        {% if value is none %}
          <span class="badge na">N/A</span>
        {% elif value >= 80 %}
          <span class="badge green">{{ value }}</span>
        {% elif value >= 50 %}
          <span class="badge amber">{{ value }}</span>
        {% else %}
          <span class="badge red">{{ value }}</span>
        {% endif %}
      </div>
    {% endfor %}
    <div class="score-row"><span>Broken links</span><span>{{ site.broken_link_count }}</span></div>

    {% if site.history and site.history|length > 1 %}
    <div class="trend">
      <svg width="240" height="40" viewBox="0 0 240 40">
        <polyline fill="none" stroke="#0a6b2d" stroke-width="2" points="
          {% for point in site.history %}{{ (loop.index0 * (240 / (site.history|length - 1))) | round(1) }},{{ (40 - ((point.seo_score or 0) * 0.4)) | round(1) }}{% if not loop.last %} {% endif %}{% endfor %}
        " />
      </svg>
      <small>SEO score trend (last {{ site.history|length }} runs)</small>
    </div>
    {% endif %}
  </div>
{% endfor %}
</div>

<div class="issues">
  <h2>Flagged Issues</h2>
  {% for site in site_reports %}
    {% for link in site.broken_links %}
      <div class="issue"><strong>{{ site.domain }}</strong> — broken link: {{ link.url }} ({{ link.status or link.error }})</div>
    {% endfor %}
    {% for match in site.policy_matches %}
      <div class="issue"><strong>{{ site.domain }}</strong> — banned term "{{ match.term }}": {{ match.context }}</div>
    {% endfor %}
    {% if site.ai_result.js_shell.is_js_shell %}
      <div class="issue"><strong>{{ site.domain }}</strong> — page is a JS shell (raw/rendered ratio {{ (site.ai_result.js_shell.ratio * 100) | round(1) }}%)</div>
    {% endif %}
  {% endfor %}
</div>
</body>
</html>
```

- [ ] **Step 2: Append `render_dashboard` to `src/report.py`**

```python
# append to src/report.py
import datetime

from jinja2 import Environment, FileSystemLoader

from src.db import get_history


def render_dashboard(site_reports: list[dict], db_path: str, template_path: str, output_path: str) -> None:
    for report in site_reports:
        report["history"] = get_history(db_path, report["domain"])

    env = Environment(loader=FileSystemLoader(searchpath="."))
    template = env.get_template(template_path)
    html = template.render(
        site_reports=site_reports,
        generated_at=datetime.datetime.now().isoformat(timespec="seconds"),
    )

    with open(output_path, "w") as f:
        f.write(html)
```

- [ ] **Step 3: Manual verification**

```bash
python3 -c "
from src.db import init_db
from src.report import render_dashboard
import tempfile, os

db_path = tempfile.mktemp(suffix='.db')
init_db(db_path)
out_path = tempfile.mktemp(suffix='.html')

site_reports = [{
    'domain': 'example.com', 'display_name': 'Example',
    'scores': {'performance': None, 'seo': 88.0, 'ai_readiness': 100.0, 'ui_ux': 90.0, 'policy': 100.0},
    'broken_link_count': 0, 'broken_links': [], 'policy_matches': [],
    'ai_result': {'js_shell': {'is_js_shell': False, 'ratio': 1.0}},
}]
render_dashboard(site_reports, db_path, 'templates/dashboard.html.j2', out_path)
content = open(out_path).read()
assert 'Example' in content and 'N/A' in content
print('dashboard render OK, length:', len(content))
os.remove(db_path); os.remove(out_path)
"
```

Run from the `seo-audit-tool/` directory. Expected: prints `dashboard render OK, length: <N>`.

- [ ] **Step 4: Commit**

```bash
git add templates/dashboard.html.j2 src/report.py
git commit -m "Add dashboard template and render_dashboard"
```

---

### Task 14: `run_audit.py` — CLI entrypoint

**Files:**
- Create: `run_audit.py`

**Interfaces:**
- Consumes: every module from Tasks 1–13 (`crawl_site`, `extract_seo_data`, `check_broken_links`, `analyze_js_shell`, `parse_robots_for_ai_crawlers`, `validate_sitemap`, `check_banned_terms`, `run_performance_checks`, `run_search_console_checks`, `init_db`, `insert_run`, `build_site_report`, `render_dashboard`).

- [ ] **Step 1: Write `run_audit.py`**

```python
#!/usr/bin/env python3
"""CLI entrypoint: python run_audit.py --sites config/sites.yaml [--out reports/]"""
import argparse
import datetime
import logging
import os

import yaml

from src.ai_readiness import analyze_js_shell, parse_robots_for_ai_crawlers, validate_sitemap
from src.crawler import crawl_site
from src.db import init_db, insert_run
from src.performance import run_performance_checks
from src.policy_checks import check_banned_terms
from src.report import build_site_report, render_dashboard
from src.search_console import run_search_console_checks
from src.seo_checks import check_broken_links, extract_seo_data

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("run_audit")


def audit_one_site(site_cfg: dict) -> dict | None:
    domain = site_cfg["domain"]
    try:
        crawl_result = crawl_site(site_cfg)
        homepage = crawl_result["pages"][0]

        seo_data = extract_seo_data(homepage["rendered"]["html"], base_url=f"https://{domain}")
        broken_links = check_broken_links(seo_data["internal_links"])

        js_shell = analyze_js_shell(homepage["raw"]["text"], homepage["rendered"]["text"])
        robots_result = parse_robots_for_ai_crawlers(crawl_result["robots_txt"] or "")
        sitemap_result = validate_sitemap(crawl_result["sitemap_xml"] or "<urlset></urlset>")
        ai_result = {"js_shell": js_shell, "robots": robots_result, "sitemap": sitemap_result}

        policy_matches = check_banned_terms(homepage["rendered"]["text"], site_cfg.get("banned_terms", []))

        perf_result = run_performance_checks(f"https://{domain}", os.environ.get("PAGESPEED_API_KEY"))
        gsc_result = run_search_console_checks(domain)

        report = build_site_report(site_cfg, crawl_result, seo_data, broken_links, ai_result, policy_matches, perf_result)
        report["gsc_result"] = gsc_result
        return report
    except Exception as exc:
        logger.error("Audit failed for %s: %s", domain, exc)
        return None


def main():
    parser = argparse.ArgumentParser(description="Run SEO/site-health audit across configured sites.")
    parser.add_argument("--sites", required=True, help="Path to sites YAML config")
    parser.add_argument("--out", default="reports", help="Output directory for dashboard.html")
    args = parser.parse_args()

    with open(args.sites) as f:
        config = yaml.safe_load(f)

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
            result_json=str(report["scores"]),
        )

    output_path = os.path.join(args.out, "dashboard.html")
    render_dashboard(site_reports, db_path, "templates/dashboard.html.j2", output_path)

    print(f"\n{'Domain':<30}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Broken':<8}")
    for r in site_reports:
        s = r["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"{r['domain']:<30}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{r['broken_link_count']:<8}")
    print(f"\nDashboard written to {output_path}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Manual verification**

```bash
python3 run_audit.py --help
```

Expected: prints usage text with `--sites` and `--out` options, no traceback.

- [ ] **Step 3: Commit**

```bash
git add run_audit.py
git commit -m "Add run_audit.py CLI entrypoint"
```

---

### Task 15: `README.md`, full test suite

**Files:**
- Create: `README.md`

**Interfaces:**
- None (documentation + environment setup task).

- [ ] **Step 1: Write `README.md`**

```markdown
# seo-audit-tool

Free, self-hosted SEO / site-health / AI-crawler-readiness audit tool for your own sites.

## Setup

1. Python 3.11+ required.
2. Create and activate a virtualenv:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

### Free PageSpeed Insights API key (optional but recommended)

1. Go to Google Cloud Console → create/select a project.
2. APIs & Services → Library → enable "PageSpeed Insights API". No billing account required.
3. APIs & Services → Credentials → Create Credentials → API key.
4. `export PAGESPEED_API_KEY=your-key-here`

Without this, Performance scores show as N/A in the dashboard — everything else still runs.

### Free Search Console API access (optional but recommended)

1. Verify each domain as a property in Google Search Console (Settings → Ownership
   verification → DNS TXT record or HTML file).
2. In the same Google Cloud project, enable the "Google Search Console API".
3. Credentials → Create Credentials → OAuth client ID → Desktop app. Download the JSON,
   save as `credentials.json` in this directory (gitignored).
4. First run will open a browser to authorize; the resulting token is cached in
   `token.json` (gitignored) so you won't re-authenticate every run.

Without `credentials.json`, GSC data shows as N/A — everything else still runs.

## Running

```bash
python run_audit.py --sites config/sites.yaml --out reports/
```

Prints a pass/fail summary table to stdout, writes `reports/dashboard.html`
(self-contained, open directly in a browser), and appends history to
`audit_history.db` (SQLite) for trend charts on future runs.

## Tests

```bash
pytest
```
```

- [ ] **Step 2: Run the full test suite** (venv from Task 1 is already active in this worktree)

```bash
pytest -v
```

Expected: all tests from Tasks 2–7 pass (10 tests total: 3 in `test_seo_checks.py`'s SEO extraction + broken-links + banned-terms groups, plus 6 in `test_ai_readiness.py`... exact count doesn't matter, 0 failures does). If anything fails, fix the implementation (not the test) unless the test itself has a bug, then rerun until green.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "Add README with setup and run instructions"
```

---

### Task 16: Live smoke test against intellifunnellabs.com

**Files:** none created — this task exercises the full pipeline built in Tasks 1–15.

**Interfaces:** none new.

- [ ] **Step 1: Run the audit against the single-site smoke config**

```bash
source venv/bin/activate
python run_audit.py --sites config/sites.smoke.yaml --out reports/
```

- [ ] **Step 2: Inspect the summary table and fix any crashes**

If `audit_one_site` catches an exception for intellifunnellabs.com, read the logged error,
fix the root cause in the relevant module (crawler/seo_checks/ai_readiness/policy_checks —
performance and search_console are expected to log a warning and return `None`, that's not
a bug), and rerun Step 1. Common real-world issues to check for if it fails:
- Redirects (http→https, www vs non-www) — `crawl_site` uses `https://{domain}` directly;
  if the site 301-redirects, `requests` follows by default but Playwright's `page.goto`
  also follows redirects, so this should work, but confirm `raw['status']` is 200 not None.
- `document.body.innerText` returning empty on a slow-loading page — if so, increase
  `timeout_ms` in `fetch_rendered_html` calls for this run only, don't change the default.

- [ ] **Step 3: Open and visually inspect `reports/dashboard.html`**

```bash
open reports/dashboard.html
```

Confirm: one scorecard for IntelliFunnel Labs with real (non-placeholder) SEO/AI-Readiness/
UI-UX/Policy scores, Performance and (if no credentials.json) GSC-derived data showing N/A,
any real broken links or JS-shell warnings appearing in the Flagged Issues section.

- [ ] **Step 4: Commit the smoke-test dashboard as evidence** (report output only, not the gitignored `*.db`)

```bash
git add reports/dashboard.html
git commit -m "Add smoke-test dashboard output for intellifunnellabs.com"
```

---

## Self-Review Notes

- **Spec coverage:** all 12 numbered items from the brief map to tasks — sites.yaml (1),
  crawler (9), seo_checks (2–3), ai_readiness (4–6), performance (10), search_console (11),
  policy_checks (7), db (8), report+dashboard (12–13), run_audit CLI (14), tests (2, 4, 7),
  README (15). Smoke test is Task 16, matching the brief's final instruction.
- **N/A handling:** every score function that can receive `None` input (`score_performance`)
  returns `None` rather than 0, and the dashboard template renders an `N/A` badge for `None`
  values — consistent with the approved spec's graceful-skip requirement.
- **Type consistency checked:** `site_cfg` dict shape (Task 1) is used identically in
  `crawler.crawl_site`, `report.build_site_report`, and `run_audit.audit_one_site`. `seo_data`
  dict shape from Task 2 is consumed identically in Tasks 12–13. `ai_result` dict shape
  (`{"js_shell":, "robots":, "sitemap":}`) is assembled once in `run_audit.py` and consumed
  identically in `report.build_site_report` and the dashboard template.
