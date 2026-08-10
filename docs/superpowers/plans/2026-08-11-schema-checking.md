# Schema.org / JSON-LD Structured-Data Checking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a new scored dimension, `schema`, validating the JSON-LD structured data
`extract_seo_data` already parses (today only checked for JSON syntax errors) against a
curated set of common schema.org types, surfaced through the whole existing stack: CLI
output, `audit_runs`/`adhoc_runs` persistence, the API, and both the Overview and per-site
report UI.

**Architecture:** A new standalone module, `src/schema_checks.py`, does extraction/
validation/scoring as pure functions (no I/O), following this codebase's existing
one-module-per-concern pattern. `src/report.py`'s `build_site_report` wires it in alongside
the existing per-page `seo`/`ui_ux` scoring loop — no new crawl step, no new parameter,
since `json_ld` already lives inside each page's `seo_data`. No database migration: `ui_ux`
and `policy` scores already ride inside the persisted JSON blob rather than as dedicated
`audit_runs` columns, and `schema` follows the identical pattern.

**Tech Stack:** Python (stdlib only for the new module — no new dependency), React/TypeScript
— matches the existing stack exactly.

## Global Constraints

- **No database migration.** `schema` (the score) and `schema_result` (the detail) live
  entirely inside `result_json`, read via `parsed.get(...)` — exactly how `ui_ux`/`policy`
  already work. Do not add a column to `audit_runs`/`adhoc_runs`.
- **Backward compatibility with existing rows is required.** Any `audit_runs`/`adhoc_runs`
  row written before this feature shipped has no `"schema"`/`"schema_result"` key in its
  stored JSON. Every read path must use `.get("schema")`/`.get("schema_result", {})` (never
  direct `["schema"]` indexing) so old rows degrade to `None`/empty rather than raising
  `KeyError`.
- **Two existing tests in `tests/test_db_queries.py` do full-dict equality on the `scores`
  dict** (`audited["scores"] == {...}`, `unaudited["scores"] == {...}`) — these WILL fail
  once `schema` is added to `list_sites_with_latest_scores`'s output unless updated. Task 4
  updates them in place; do not just add new tests alongside stale ones.
- **`templates/dashboard.html.j2` needs no change** — it already iterates
  `site.scores.items()` generically, so the new `schema` key appears automatically.
- **Framed as structured-data completeness, not Google rich-result eligibility.** Comments/
  docstrings should not claim alignment with Google's specific rich-results requirements.
- **No live network calls, no live Playwright/subprocess calls in automated tests** — matches
  every prior sub-project. The one live check happens in Task 9's manual smoke test, reusing
  the already-built ad-hoc-scoring `/api/adhoc/run` endpoint against `https://example.com`
  (the same safe, stable, already-vetted target the ad-hoc-scoring branch's own smoke test
  used) rather than introducing a new live-network pattern.

---

### Task 1: `src/schema_checks.py` — extraction, validation, scoring

**Files:**
- Create: `src/schema_checks.py`
- Test: `tests/test_schema_checks.py`

**Interfaces:**
- Produces: `SCHEMA_REQUIREMENTS: dict[str, dict]`, `extract_schema_entities(json_ld: list[dict]) -> list[dict]`,
  `check_schema_entities(entities: list[dict]) -> list[dict]`, `score_schema(json_ld: list[dict]) -> float`.
  Consumed by Task 2 (`src/report.py`). `json_ld` here is exactly the shape
  `src/seo_checks.py`'s `extract_seo_data` already produces:
  `[{"raw": str, "parsed": Any | None, "error": str | None}, ...]`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_schema_checks.py
from src.schema_checks import check_schema_entities, extract_schema_entities, score_schema


def test_extract_schema_entities_empty_when_no_json_ld():
    assert extract_schema_entities([]) == []


def test_extract_schema_entities_flat_object():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "Organization", "name": "Acme", "url": "https://acme.com"}}]
    entities = extract_schema_entities(json_ld)
    assert entities == [{"type": "Organization", "properties": {"name": "Acme", "url": "https://acme.com"}}]


def test_extract_schema_entities_flattens_graph():
    json_ld = [{"raw": "...", "error": None, "parsed": {
        "@graph": [
            {"@type": "Organization", "name": "Acme"},
            {"@type": "WebSite", "name": "Acme Site", "url": "https://acme.com"},
        ]
    }}]
    entities = extract_schema_entities(json_ld)
    assert len(entities) == 2
    assert {e["type"] for e in entities} == {"Organization", "WebSite"}


def test_extract_schema_entities_flattens_multi_root_array():
    json_ld = [{"raw": "...", "error": None, "parsed": [
        {"@type": "Organization", "name": "Acme"},
        {"@type": "BreadcrumbList", "itemListElement": []},
    ]}]
    entities = extract_schema_entities(json_ld)
    assert len(entities) == 2


def test_extract_schema_entities_skips_blocks_with_parse_error():
    json_ld = [{"raw": "not json", "error": "Expecting value", "parsed": None}]
    assert extract_schema_entities(json_ld) == []


def test_check_schema_entities_complete_organization_has_no_missing():
    entities = [{"type": "Organization", "properties": {"name": "Acme", "url": "https://acme.com", "logo": "x", "sameAs": [], "contactPoint": {}}}]
    result = check_schema_entities(entities)
    assert result == [{"type": "Organization", "recognized": True, "missing_required": [], "missing_recommended": []}]


def test_check_schema_entities_reports_missing_required_and_recommended():
    entities = [{"type": "Product", "properties": {"name": "Widget"}}]
    result = check_schema_entities(entities)
    assert result[0]["recognized"] is True
    assert result[0]["missing_required"] == []
    assert set(result[0]["missing_recommended"]) == {"image", "description", "offers", "aggregateRating", "review"}


def test_check_schema_entities_missing_required_property():
    entities = [{"type": "Article", "properties": {"headline": "Title only"}}]
    result = check_schema_entities(entities)
    assert result[0]["missing_required"] == ["datePublished"]


def test_check_schema_entities_unrecognized_type():
    entities = [{"type": "SomeUnknownType", "properties": {}}]
    result = check_schema_entities(entities)
    assert result == [{"type": "SomeUnknownType", "recognized": False, "missing_required": [], "missing_recommended": []}]


def test_check_schema_entities_matches_type_from_list():
    entities = [{"type": ["Thing", "Product"], "properties": {"name": "Widget", "offers": {}}}]
    result = check_schema_entities(entities)
    assert result[0]["recognized"] is True
    assert result[0]["type"] == ["Thing", "Product"]


def test_check_schema_entities_local_business_alias_uses_same_requirements_as_local_business():
    entities = [{"type": "Restaurant", "properties": {"name": "Cafe"}}]
    result = check_schema_entities(entities)
    assert result[0]["recognized"] is True
    assert result[0]["missing_required"] == ["address"]


def test_score_schema_no_json_ld_returns_sixty():
    assert score_schema([]) == 60.0


def test_score_schema_complete_organization_scores_full():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "Organization", "name": "Acme", "url": "https://acme.com", "logo": "x", "sameAs": [], "contactPoint": {}}}]
    assert score_schema(json_ld) == 100.0


def test_score_schema_deducts_for_parse_error():
    json_ld = [{"raw": "bad", "error": "Expecting value", "parsed": None}]
    assert score_schema(json_ld) == 85.0


def test_score_schema_deducts_for_unrecognized_type():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "SomeUnknownType", "foo": "bar"}}]
    assert score_schema(json_ld) == 90.0


def test_score_schema_deducts_for_missing_required_and_recommended():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "Article", "headline": "Title"}}]
    # missing required: datePublished (-15); missing recommended: author, image, dateModified (-5 each = -15)
    assert score_schema(json_ld) == 70.0


def test_score_schema_floors_at_zero():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "Product", "name": "x"}} for _ in range(10)]
    assert score_schema(json_ld) == 0.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_schema_checks.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.schema_checks'`

- [ ] **Step 3: Write the implementation**

```python
# src/schema_checks.py
"""Schema.org / JSON-LD structured-data extraction, validation, and scoring.
Scoped to a curated set of common types (not full schema.org coverage) --
framed as structured-data completeness against schema.org's own core
properties, not a claim of Google rich-result eligibility (which is
Google's call and changes over time)."""

SCHEMA_REQUIREMENTS = {
    "Organization": {"required": ["name", "url"], "recommended": ["logo", "sameAs", "contactPoint"]},
    "WebSite": {"required": ["name", "url"], "recommended": ["potentialAction"]},
    "WebPage": {"required": ["name"], "recommended": ["description", "url"]},
    "BreadcrumbList": {"required": ["itemListElement"], "recommended": []},
    "Article": {"required": ["headline", "datePublished"], "recommended": ["author", "image", "dateModified"]},
    "BlogPosting": {"required": ["headline", "datePublished"], "recommended": ["author", "image", "dateModified"]},
    "NewsArticle": {"required": ["headline", "datePublished"], "recommended": ["author", "image", "dateModified"]},
    "Product": {"required": ["name"], "recommended": ["image", "description", "offers", "aggregateRating", "review"]},
    "FAQPage": {"required": ["mainEntity"], "recommended": []},
    "LocalBusiness": {"required": ["name", "address"], "recommended": ["telephone", "openingHours", "geo"]},
}

# Common LocalBusiness subtypes, mapped to the same requirement set as LocalBusiness
# rather than pattern-matching on the type string (explicit, predictable, testable).
for _alias in ("Restaurant", "Store", "ProfessionalService"):
    SCHEMA_REQUIREMENTS[_alias] = SCHEMA_REQUIREMENTS["LocalBusiness"]


def _flatten_entity(node, out: list[dict]) -> None:
    if not isinstance(node, dict):
        return
    graph = node.get("@graph")
    if isinstance(graph, list):
        for item in graph:
            _flatten_entity(item, out)
        return
    out.append({"type": node.get("@type"), "properties": {k: v for k, v in node.items() if not k.startswith("@")}})


def extract_schema_entities(json_ld: list[dict]) -> list[dict]:
    """Flattens @graph-wrapped and multi-root JSON-LD blocks (both common in
    real-world CMS output) into one flat list of {"type", "properties"} entities.
    Blocks that failed to parse are skipped -- their parse failure is scored
    separately by score_schema."""
    entities = []
    for block in json_ld:
        if block.get("error") or block.get("parsed") is None:
            continue
        parsed = block["parsed"]
        if isinstance(parsed, list):
            for item in parsed:
                _flatten_entity(item, entities)
        else:
            _flatten_entity(parsed, entities)
    return entities


def check_schema_entities(entities: list[dict]) -> list[dict]:
    """For each entity, returns {"type", "recognized", "missing_required",
    "missing_recommended"} -- used both for scoring and for the report's
    display list of what structured data was found and what's incomplete."""
    results = []
    for entity in entities:
        entity_type = entity["type"]
        recognized_name = None
        if isinstance(entity_type, list):
            recognized_name = next((t for t in entity_type if t in SCHEMA_REQUIREMENTS), None)
        elif entity_type in SCHEMA_REQUIREMENTS:
            recognized_name = entity_type

        if recognized_name is None:
            results.append({
                "type": entity_type,
                "recognized": False,
                "missing_required": [],
                "missing_recommended": [],
            })
            continue

        requirements = SCHEMA_REQUIREMENTS[recognized_name]
        properties = entity["properties"]
        missing_required = [p for p in requirements["required"] if p not in properties]
        missing_recommended = [p for p in requirements["recommended"] if p not in properties]
        results.append({
            "type": entity_type,
            "recognized": True,
            "missing_required": missing_required,
            "missing_recommended": missing_recommended,
        })
    return results


def score_schema(json_ld: list[dict]) -> float:
    if not json_ld:
        return 60.0

    entities = extract_schema_entities(json_ld)

    score = 100.0
    for block in json_ld:
        if block.get("error"):
            score -= 15

    for finding in check_schema_entities(entities):
        if not finding["recognized"]:
            score -= 10
            continue
        score -= len(finding["missing_required"]) * 15
        score -= len(finding["missing_recommended"]) * 5

    return max(0.0, round(score, 1))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_schema_checks.py -v`
Expected: 15 passed

- [ ] **Step 5: Commit**

```bash
git add src/schema_checks.py tests/test_schema_checks.py
git commit -m "Add schema.org/JSON-LD structured-data extraction, validation, and scoring"
```

---

### Task 2: Wire schema scoring into `src/report.py`

**Files:**
- Modify: `src/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `extract_schema_entities`, `check_schema_entities`, `score_schema` (Task 1).
- Produces: `build_site_report`'s returned dict gains `scores["schema"]` (averaged across
  pages, same pattern as `seo`/`ui_ux`) and a top-level `schema_result: {"entities": [...]}`
  (aggregated across ALL crawled pages, same pattern as `broken_links`/`policy_matches`).
  Consumed by Task 3 (`run_audit.py`).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_report.py` (the file already defines `FULL_SEO_DATA`, `CLEAN_ROBOTS`,
`NORMAL_JS_SHELL` — `FULL_SEO_DATA["json_ld"]` is already `[]`):

```python
def test_build_site_report_includes_schema_score_and_result():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    page_with_org = {
        **FULL_SEO_DATA,
        "json_ld": [{"raw": "...", "error": None, "parsed": {"@type": "Organization", "name": "Example", "url": "https://example.com"}}],
    }

    report = build_site_report(
        site_cfg, {}, [page_with_org], [NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    assert report["scores"]["schema"] == 85.0  # Organization: required met, missing 3 recommended (-5 each)
    assert report["schema_result"]["entities"] == [{
        "type": "Organization", "recognized": True,
        "missing_required": [], "missing_recommended": ["logo", "sameAs", "contactPoint"],
    }]


def test_build_site_report_schema_defaults_to_sixty_when_no_json_ld():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}

    report = build_site_report(
        site_cfg, {}, [FULL_SEO_DATA], [NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    assert report["scores"]["schema"] == 60.0
    assert report["schema_result"]["entities"] == []


def test_build_site_report_aggregates_schema_entities_across_pages():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    page_a = {**FULL_SEO_DATA, "json_ld": [{"raw": "...", "error": None, "parsed": {"@type": "BreadcrumbList", "itemListElement": []}}]}
    page_b = {**FULL_SEO_DATA, "json_ld": [{"raw": "...", "error": None, "parsed": {"@type": "FAQPage", "mainEntity": []}}]}

    report = build_site_report(
        site_cfg, {}, [page_a, page_b], [NORMAL_JS_SHELL, NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    types_found = {e["type"] for e in report["schema_result"]["entities"]}
    assert types_found == {"BreadcrumbList", "FAQPage"}
    assert report["scores"]["schema"] == 100.0  # both pages' single entity fully satisfies its type
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_report.py -v`
Expected: FAIL — `KeyError: 'schema'` (key doesn't exist in `build_site_report`'s output yet)

- [ ] **Step 3: Write the implementation**

In `src/report.py`, change the import block from:

```python
from jinja2 import Environment, FileSystemLoader

from src.db import get_history
```

to:

```python
from jinja2 import Environment, FileSystemLoader

from src.db import get_history
from src.schema_checks import check_schema_entities, extract_schema_entities, score_schema
```

Replace the full contents of `build_site_report` with:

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

    return {
        "domain": site_cfg["domain"],
        "display_name": site_cfg.get("display_name", site_cfg["domain"]),
        "scores": {
            "performance": perf_score,
            "seo": seo_score,
            "ai_readiness": ai_score,
            "ui_ux": ui_ux_score,
            "policy": policy_score,
            "schema": schema_score,
        },
        "broken_link_count": broken_count,
        "pages_crawled": len(per_page_seo_data),
        "seo_data": per_page_seo_data[0] if per_page_seo_data else {},
        "broken_links": [link for link in broken_links if link["broken"]],
        "ai_result": ai_result,
        "policy_matches": policy_matches,
        "perf_result": perf_result,
        "schema_result": {"entities": all_schema_entities},
    }
```

Note: every other field/behavior in this function is unchanged — only the three additions
(`schema_scores`/`all_schema_entities` accumulation in the loop, `schema_score` computation,
and the two new keys in the returned dict) are new.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_report.py -v`
Expected: all passed (existing tests + 3 new)

- [ ] **Step 5: Commit**

```bash
git add src/report.py tests/test_report.py
git commit -m "Wire schema scoring into build_site_report"
```

---

### Task 3: Persist `schema_result`, add Schema to CLI output

**Files:**
- Modify: `run_audit.py`
- Test: `tests/test_run_audit.py`

**Interfaces:**
- Consumes: `report["schema_result"]`, `report["scores"]["schema"]` (Task 2).

- [ ] **Step 1: Write the failing test**

Append to `tests/test_run_audit.py`:

```python
def test_build_result_json_includes_schema_result():
    report = {
        "domain": "example.com", "display_name": "Example",
        "scores": {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 85.0, "policy": 100.0, "schema": 85.0},
        "broken_link_count": 0, "pages_crawled": 1, "seo_data": {}, "broken_links": [],
        "ai_result": {}, "policy_matches": [], "perf_result": None, "gsc_result": None,
        "schema_result": {"entities": []},
    }

    result_json = build_result_json(report)
    parsed = json.loads(result_json)

    assert parsed["schema_result"] == {"entities": []}
    assert parsed["schema"] == 85.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_audit.py -v`
Expected: FAIL — `KeyError: 'schema_result'` (not yet included in `build_result_json`'s output)

- [ ] **Step 3: Write the implementation**

In `run_audit.py`, change `build_result_json` from:

```python
def build_result_json(report: dict) -> str:
    return json.dumps(report["scores"] | {
        "pages_crawled": report["pages_crawled"],
        "seo_data": report["seo_data"],
        "broken_links": report["broken_links"],
        "ai_result": report["ai_result"],
        "policy_matches": report["policy_matches"],
        "perf_result": report["perf_result"],
        "gsc_result": report["gsc_result"],
    })
```

to:

```python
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
```

Then add a `Schema` column to the CLI summary table in **both** places it's printed. In the
`--adhoc-url` branch, change:

```python
        s = report["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"\n{'Domain':<30}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Broken':<8}")
        print(f"{report['domain']:<30}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{report['broken_link_count']:<8}")
        return
```

to:

```python
        s = report["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"\n{'Domain':<30}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Schema':<8}{'Broken':<8}")
        print(f"{report['domain']:<30}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{fmt(s['schema']):<8}{report['broken_link_count']:<8}")
        return
```

And in the normal (non-adhoc) branch near the end of `main()`, change:

```python
    print(f"\n{'Domain':<30}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Broken':<8}")
    for r in site_reports:
        s = r["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"{r['domain']:<30}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{r['broken_link_count']:<8}")
    print(dashboard_note)
```

to:

```python
    print(f"\n{'Domain':<30}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Schema':<8}{'Broken':<8}")
    for r in site_reports:
        s = r["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"{r['domain']:<30}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{fmt(s['schema']):<8}{r['broken_link_count']:<8}")
    print(dashboard_note)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_run_audit.py -v`
Expected: all passed (existing tests + 1 new)

- [ ] **Step 5: Commit**

```bash
git add run_audit.py tests/test_run_audit.py
git commit -m "Persist schema_result and add Schema column to CLI summary output"
```

---

### Task 4: Surface `schema` in the web API

**Files:**
- Modify: `web/backend/db_queries.py`
- Test: `tests/test_db_queries.py`

**Interfaces:**
- Consumes: `parsed.get("schema")`, `parsed.get("schema_result", {})` from persisted
  `result_json` (Task 3).
- Produces: `list_sites_with_latest_scores`'s returned `scores` dict gains a `schema` key;
  `list_all_issues` gains a new `schema_missing_required` issue type. Consumed by Task 5's
  frontend types.

- [ ] **Step 1: Update the two existing full-dict-equality assertions, then add new tests**

In `tests/test_db_queries.py`, `test_list_sites_with_latest_scores_includes_unaudited_sites`
currently asserts:

```python
    assert audited["scores"] == {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0}
```
```python
    assert unaudited["scores"] == {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None}
```

Change these two lines (and only these two lines — the rest of the test is unchanged) to:

```python
    # seeded_db's stored result_json predates the "schema" field (a realistic
    # scenario for any row persisted before this feature shipped) -- confirms
    # parsed.get("schema") degrades gracefully to None rather than KeyError.
    assert audited["scores"] == {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": None}
```
```python
    assert unaudited["scores"] == {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None}
```

Then append these new tests to the same file:

```python
def test_list_sites_with_latest_scores_includes_schema_when_present(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": 85.0,
        "seo_data": {}, "broken_links": [], "ai_result": {}, "policy_matches": [],
        "perf_result": None, "gsc_result": None, "schema_result": {"entities": []},
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("audited.com", "2026-08-09T00:00:00", None, 90.0, 100.0, 2, json.dumps(result)),
    )
    conn.commit()
    conn.close()

    results = list_sites_with_latest_scores(db_path, [{"domain": "audited.com", "display_name": "Audited Co"}])

    assert results[0]["scores"]["schema"] == 85.0


def test_list_all_issues_includes_schema_missing_required(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": 70.0,
        "seo_data": {}, "broken_links": [], "ai_result": {}, "policy_matches": [],
        "perf_result": None, "gsc_result": None,
        "schema_result": {"entities": [
            {"type": "Article", "recognized": True, "missing_required": ["datePublished"], "missing_recommended": []},
            {"type": "WebSite", "recognized": True, "missing_required": [], "missing_recommended": ["potentialAction"]},
        ]},
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("flagged.com", "2026-08-09T00:00:00", None, 90.0, 100.0, 0, json.dumps(result)),
    )
    conn.commit()
    conn.close()

    issues = list_all_issues(db_path, [{"domain": "flagged.com", "display_name": "Flagged Co"}])

    schema_issues = [i for i in issues if i["type"] == "schema_missing_required"]
    assert len(schema_issues) == 1
    assert schema_issues[0]["severity"] == "important"
    assert "Article" in schema_issues[0]["detail"]
    assert "datePublished" in schema_issues[0]["detail"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_db_queries.py -v`
Expected: FAIL — the two updated assertions fail (missing `schema` key in actual output),
and the two new tests fail (new query behavior not implemented yet)

- [ ] **Step 3: Write the implementation**

In `web/backend/db_queries.py`'s `list_sites_with_latest_scores`, change the unaudited-site
default block from:

```python
            if row is None:
                results.append({
                    "domain": domain,
                    "display_name": site.get("display_name", domain),
                    "run_timestamp": None,
                    "scores": {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None},
                    "broken_link_count": None,
                })
                continue
```

to:

```python
            if row is None:
                results.append({
                    "domain": domain,
                    "display_name": site.get("display_name", domain),
                    "run_timestamp": None,
                    "scores": {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None},
                    "broken_link_count": None,
                })
                continue
```

and the audited-site block from:

```python
            parsed = json.loads(row["result_json"])
            results.append({
                "domain": domain,
                "display_name": site.get("display_name", domain),
                "run_timestamp": row["run_timestamp"],
                "scores": {
                    "performance": row["performance_score"],
                    "seo": row["seo_score"],
                    "ai_readiness": row["ai_readiness_score"],
                    "ui_ux": parsed.get("ui_ux"),
                    "policy": parsed.get("policy"),
                },
                "broken_link_count": row["broken_link_count"],
            })
```

to:

```python
            parsed = json.loads(row["result_json"])
            results.append({
                "domain": domain,
                "display_name": site.get("display_name", domain),
                "run_timestamp": row["run_timestamp"],
                "scores": {
                    "performance": row["performance_score"],
                    "seo": row["seo_score"],
                    "ai_readiness": row["ai_readiness_score"],
                    "ui_ux": parsed.get("ui_ux"),
                    "policy": parsed.get("policy"),
                    "schema": parsed.get("schema"),
                },
                "broken_link_count": row["broken_link_count"],
            })
```

In `list_all_issues`, add this block right after the existing `js_shell` block (after the
`if js_shell.get("is_js_shell"):` block's closing, before `return issues`):

```python
            for finding in parsed.get("schema_result", {}).get("entities", []):
                if finding.get("missing_required"):
                    missing = finding["missing_required"]
                    plural = "y" if len(missing) == 1 else "ies"
                    issues.append({
                        "domain": domain,
                        "type": "schema_missing_required",
                        "severity": "important",
                        "detail": f"{finding.get('type')} missing required propert{plural}: {', '.join(missing)}",
                    })
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_db_queries.py -v`
Expected: all passed (existing tests updated and passing + 2 new)

- [ ] **Step 5: Commit**

```bash
git add web/backend/db_queries.py tests/test_db_queries.py
git commit -m "Surface schema score and missing-required-property issues in the web API"
```

---

### Task 5: Frontend types

**Files:**
- Modify: `web/frontend/src/api.ts`

**Interfaces:**
- Produces: `SiteScores.schema: number | null` — consumed by Tasks 6-7.

- [ ] **Step 1: In `web/frontend/src/api.ts`, change `SiteScores` from**

```typescript
export interface SiteScores {
  performance: number | null
  seo: number | null
  ai_readiness: number | null
  ui_ux: number | null
  policy: number | null
}
```

to:

```typescript
export interface SiteScores {
  performance: number | null
  seo: number | null
  ai_readiness: number | null
  ui_ux: number | null
  policy: number | null
  schema: number | null
}
```

- [ ] **Step 2: Verify it compiles**

Run: `cd web/frontend && npx tsc --noEmit`
Expected: no errors

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/api.ts
git commit -m "Add schema field to SiteScores type"
```

---

### Task 6: Overview page — sort + score display

**Files:**
- Modify: `web/frontend/src/pages/Overview.tsx`

**Interfaces:**
- Consumes: `SiteScores.schema` (Task 5).

- [ ] **Step 1: In `web/frontend/src/pages/Overview.tsx`, change the `sortKeys` line from**

```tsx
  const sortKeys: SortKey[] = ['domain', 'performance', 'seo', 'ai_readiness', 'ui_ux', 'policy']
```

to:

```tsx
  const sortKeys: SortKey[] = ['domain', 'performance', 'seo', 'ai_readiness', 'ui_ux', 'policy', 'schema']
```

- [ ] **Step 2: Add a Schema row to each site card**, changing:

```tsx
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Performance</span><Badge value={site.scores.performance} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">SEO</span><Badge value={site.scores.seo} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">AI Readiness</span><Badge value={site.scores.ai_readiness} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">UI/UX</span><Badge value={site.scores.ui_ux} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Policy</span><Badge value={site.scores.policy} /></div>
              </div>
```

to:

```tsx
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Performance</span><Badge value={site.scores.performance} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">SEO</span><Badge value={site.scores.seo} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">AI Readiness</span><Badge value={site.scores.ai_readiness} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">UI/UX</span><Badge value={site.scores.ui_ux} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Policy</span><Badge value={site.scores.policy} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Schema</span><Badge value={site.scores.schema} /></div>
              </div>
```

- [ ] **Step 3: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 4: Commit**

```bash
git add web/frontend/src/pages/Overview.tsx
git commit -m "Add Schema to Overview's sort options and score cards"
```

---

### Task 7: `ReportSections.tsx` — score badge + Structured Data section

**Files:**
- Modify: `web/frontend/src/components/ReportSections.tsx`

**Interfaces:**
- Consumes: `report.schema` (score), `report.schema_result.entities` (Task 2/3's persisted
  shape). Used by both `SiteDetail.tsx` and `ScoreSite.tsx` (both already consume
  `ReportSections` — no changes needed in either of those files, they pass `report` through
  unchanged).

- [ ] **Step 1: Add a Schema badge to the score grid**, changing:

```tsx
      <Card>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Performance</span><Badge value={report.performance} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">SEO</span><Badge value={report.seo} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">AI Readiness</span><Badge value={report.ai_readiness} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">UI/UX</span><Badge value={report.ui_ux} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Policy</span><Badge value={report.policy} /></div>
        </div>
      </Card>
```

to:

```tsx
      <Card>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Performance</span><Badge value={report.performance} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">SEO</span><Badge value={report.seo} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">AI Readiness</span><Badge value={report.ai_readiness} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">UI/UX</span><Badge value={report.ui_ux} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Policy</span><Badge value={report.policy} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Schema</span><Badge value={report.schema} /></div>
        </div>
      </Card>
```

- [ ] **Step 2: Add a new "Structured Data" section**, immediately after the "AI Crawler
Readiness" `Card` and before the "Policy" `Card`. Insert this block between them:

```tsx
      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Structured Data</h2>
        {report.schema_result?.entities?.length ? (
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-3 py-2 text-left">Type</th>
                  <th className="px-3 py-2 text-left">Missing required</th>
                  <th className="px-3 py-2 text-left">Missing recommended</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {report.schema_result.entities.map((entity: any, i: number) => (
                  <tr key={i} className="hover:bg-slate-50">
                    <td className="px-3 py-2">
                      {Array.isArray(entity.type) ? entity.type.join(', ') : (entity.type ?? 'Unrecognized')}
                      {!entity.recognized && <span className="ml-2 text-xs italic text-slate-400">(unrecognized type)</span>}
                    </td>
                    <td className="px-3 py-2 text-red-700">{entity.missing_required?.join(', ') || '—'}</td>
                    <td className="px-3 py-2 text-amber-700">{entity.missing_recommended?.join(', ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm italic text-slate-400">No structured data (JSON-LD) found on this site.</p>
        )}
      </Card>
```

So the file's section order becomes: score grid → SEO → Broken Links → AI Crawler Readiness
→ **Structured Data (new)** → Policy → Core Web Vitals → Search Console.

- [ ] **Step 3: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 4: Commit**

```bash
git add web/frontend/src/components/ReportSections.tsx
git commit -m "Add Schema badge and Structured Data section to ReportSections"
```

---

### Task 8: README documentation

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Append a "## Structured data (schema.org) checking" section**

Add after the existing "## Ad-hoc website scoring" section:

```markdown
## Structured data (schema.org) checking

Every audit now scores a 6th dimension, **Schema** (0-100), alongside Performance/SEO/AI
Readiness/UI-UX/Policy. It validates any JSON-LD (`<script type="application/ld+json">`)
found on each crawled page against a curated set of common schema.org types —
`Organization`, `WebSite`, `WebPage`, `BreadcrumbList`, `Article`/`BlogPosting`/
`NewsArticle`, `Product`, `FAQPage`, and `LocalBusiness` (plus a few common subtypes) —
checking for each type's core required and recommended properties. This checks
structured-data *completeness*, not Google's specific rich-result eligibility rules (which
are Google's call and change independently of this tool).

A site with no JSON-LD at all scores 60 (a nudge to add it, not a failure — structured data
is optional but recommended). The per-site report's "Structured Data" section lists every
detected type and what's missing from it; sites missing a *required* property for a
recognized type also show up as an issue on the Site Audit page.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document schema.org/JSON-LD structured-data checking"
```

---

### Task 9: Live smoke test

- [ ] **Step 1: Run the full test suite**

Run: `pytest -v`
Expected: all tests pass (all prior sub-project tests + all schema-checking tests from
Tasks 1-4)

- [ ] **Step 2: Build the frontend**

Run: `cd web/frontend && npm run build`
Expected: build succeeds

- [ ] **Step 3: Start the backend**

```bash
source venv/bin/activate
nohup uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 > /tmp/schema_smoke.log 2>&1 &
sleep 2
```

- [ ] **Step 4: Run a real audit against a small, stable public site**

Reuse the already-built ad-hoc-scoring endpoint against `https://example.com` — the same
safe, minimal, always-available target the ad-hoc-scoring branch's own live smoke test used,
so this doesn't hammer this project's configured sites or an arbitrary third party.

```bash
RUN_ID=$(curl -s -X POST http://127.0.0.1:8000/api/adhoc/run -H "Content-Type: application/json" -d '{"url": "example.com"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['run_id'])")
curl -s -N "http://127.0.0.1:8000/api/runs/$RUN_ID/stream" --max-time 60
```

Confirm the stream ends with a `done` event and exit code `0`. Then:

```bash
curl -s http://127.0.0.1:8000/api/adhoc/history | python3 -m json.tool
```

Confirm the entry for `example.com` has `"schema": 60.0` in its `report` (example.com has no
JSON-LD, so this confirms the whole pipeline — crawl → `score_schema` → `build_result_json`
→ `insert_adhoc_run` → `list_adhoc_history` → API response — wires together correctly for a
real live crawl, not just in unit tests) and `"schema_result": {"entities": []}`.

- [ ] **Step 5: Visual check**

Using Playwright (a throwaway Python script, same approach as prior sub-projects' final
smoke tests — this repo's venv already has Playwright/Chromium installed), open `/score`,
confirm the Structured Data section for the just-completed `example.com` run shows "No
structured data (JSON-LD) found on this site." with no console errors, and confirm the score
grid shows a `Schema` badge with value `60`. Screenshot it and read the screenshot with your
Read tool to visually confirm it renders correctly (styled card, not raw/broken HTML).

- [ ] **Step 6: Stop the server**

```bash
lsof -ti:8000 -sTCP:LISTEN | xargs -r kill
```

- [ ] **Step 7: If everything passed, there's nothing further to commit**

This task is verification-only unless a step found something to fix, in which case commit
that fix with a clear message.
