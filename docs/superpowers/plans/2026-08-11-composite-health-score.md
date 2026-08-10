# Composite Health Score Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a single weighted `overall` score (0-100) summarizing the 6 existing
per-category scores, following the "one headline number, details below" pattern — displayed
prominently on Overview and each site's report, with Overview defaulting to rank sites by it.

**Architecture:** A pure function, `score_overall(scores: dict) -> float | None`, added to
`src/report.py` alongside the other `score_*` functions, called at the end of
`build_site_report` after the 6 category scores are computed. Rides the same JSON-blob
persistence pattern every prior score addition (`ui_ux`, `policy`, `schema`) used — no
database migration.

**Tech Stack:** Python, React/TypeScript — matches the existing stack exactly, no new
dependency.

## Global Constraints

- **No database migration.** `overall` lives entirely inside `result_json`, read via
  `parsed.get("overall")` everywhere — never direct indexing.
- **Backward compatibility with existing rows is required**, same as every prior score
  addition: old rows lack the `overall` key and must degrade to `None`, not `KeyError`.
- **The CLI's print statements directly index `s['overall']`** (not `.get`) — this is safe
  ONLY because `build_site_report` (the sole producer of real `report` dicts reaching that
  code path) now always includes it. One existing test in `tests/test_run_audit.py`
  (`test_main_adhoc_url_builds_synthetic_site_cfg_and_calls_audit_one_site`) mocks
  `audit_one_site` to return a hand-built dict that runs through `main()`'s real print
  statements — its `scores` dict must be updated to include `"overall"` or this test will
  `KeyError`. Task 2 updates it; do not skip this.
- **`Badge`'s new `size` prop must default to the existing behavior** (`'sm'`) so every
  current call site (which doesn't pass `size`) renders identically to before.
- **No live network calls, no live Playwright/subprocess calls in automated tests** — matches
  every prior sub-project. Task 9's live check reuses the ad-hoc-scoring endpoint against
  `https://example.com`, same as every prior sub-project's final smoke test.

---

### Task 1: `score_overall` in `src/report.py`

**Files:**
- Modify: `src/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Produces: `WEIGHTS: dict[str, float]`, `score_overall(scores: dict) -> float | None`.
  `build_site_report`'s returned `scores` sub-dict gains an `"overall"` key. Consumed by
  Tasks 2-3 and the frontend (Tasks 4-7).

- [ ] **Step 1: Write the failing tests**

Change the import line at the top of `tests/test_report.py` from:

```python
from src.report import score_ai_readiness, build_site_report
```

to:

```python
from src.report import build_site_report, score_ai_readiness, score_overall
```

Then append these tests:

```python
def test_score_overall_weighted_average_with_all_scores_present():
    scores = {"performance": 80.0, "seo": 90.0, "ai_readiness": 70.0, "ui_ux": 60.0, "policy": 100.0, "schema": 50.0}
    # 0.25*90 + 0.20*80 + 0.15*100 + 0.15*70 + 0.15*60 + 0.10*50 = 78.0
    assert score_overall(scores) == 78.0


def test_score_overall_renormalizes_when_performance_missing():
    scores = {"performance": None, "seo": 90.0, "ai_readiness": 70.0, "ui_ux": 60.0, "policy": 100.0, "schema": 50.0}
    # total_weight = .25+.15+.15+.15+.10 = 0.80
    # weighted_sum = .25*90 + .15*100 + .15*70 + .15*60 + .10*50 = 62.0
    # 62.0 / 0.80 = 77.5
    assert score_overall(scores) == 77.5


def test_score_overall_returns_none_when_all_scores_missing():
    scores = {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None}
    assert score_overall(scores) is None


def test_score_overall_ignores_unrelated_keys():
    scores = {"performance": 100.0, "seo": 100.0, "ai_readiness": 100.0, "ui_ux": 100.0, "policy": 100.0, "schema": 100.0, "overall": 999.0}
    assert score_overall(scores) == 100.0


def test_build_site_report_includes_overall_score():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}

    report = build_site_report(
        site_cfg, {}, [FULL_SEO_DATA], [NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    # FULL_SEO_DATA + CLEAN_ROBOTS + this sitemap + no banned_terms + no json_ld + no perf_result
    # produces seo=100, ui_ux=100, ai_readiness=100, policy=100, schema=60, performance=None.
    # total_weight (performance excluded) = .25+.15+.15+.15+.10 = 0.80
    # weighted_sum = .25*100 + .15*100 + .15*100 + .15*100 + .10*60 = 76.0
    # 76.0 / 0.80 = 95.0
    assert report["scores"]["overall"] == 95.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_report.py -v`
Expected: FAIL — `ImportError: cannot import name 'score_overall'`

- [ ] **Step 3: Write the implementation**

In `src/report.py`, add this after `score_policy` and before `build_site_report`:

```python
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
```

Then change `build_site_report`'s return statement. Replace:

```python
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

with:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_report.py -v`
Expected: all passed (existing tests + 5 new)

- [ ] **Step 5: Commit**

```bash
git add src/report.py tests/test_report.py
git commit -m "Add score_overall composite health score, wire into build_site_report"
```

---

### Task 2: CLI output — Overall column

**Files:**
- Modify: `run_audit.py`
- Test: `tests/test_run_audit.py`

**Interfaces:**
- Consumes: `report["scores"]["overall"]` (Task 1).

- [ ] **Step 1: Update the one existing test that runs through the CLI print path**

In `tests/test_run_audit.py`, find `test_main_adhoc_url_builds_synthetic_site_cfg_and_calls_audit_one_site`.
Its `fake_audit_one_site` function returns a hand-built dict — change the `"scores"` line
inside it from:

```python
            "scores": {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 85.0, "policy": 100.0, "schema": 100.0},
```

to:

```python
            "scores": {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 85.0, "policy": 100.0, "schema": 100.0, "overall": 94.0},
```

(Only this one line changes — nothing else in that test. `94.0` isn't asserted anywhere in
this test; it just needs to exist so `main()`'s print statement, which indexes
`s['overall']` directly, doesn't `KeyError`.)

- [ ] **Step 2: Run the test to confirm it currently passes** (this is a prerequisite fix,
not a new failing test — the CLI code doesn't reference `overall` yet)

Run: `pytest tests/test_run_audit.py -v`
Expected: all passed (this step is establishing a clean baseline before Step 3's code change)

- [ ] **Step 3: Add the Overall column to both CLI print locations**

In `run_audit.py`, the `--adhoc-url` branch currently has:

```python
        s = report["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"\n{'Domain':<30}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Schema':<8}{'Broken':<8}")
        print(f"{report['domain']:<30}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{fmt(s['schema']):<8}{report['broken_link_count']:<8}")
        return
```

Change to:

```python
        s = report["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"\n{'Domain':<30}{'Overall':<8}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Schema':<8}{'Broken':<8}")
        print(f"{report['domain']:<30}{fmt(s['overall']):<8}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{fmt(s['schema']):<8}{report['broken_link_count']:<8}")
        return
```

And the normal (non-adhoc) branch near the end of `main()`, currently:

```python
    print(f"\n{'Domain':<30}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Schema':<8}{'Broken':<8}")
    for r in site_reports:
        s = r["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"{r['domain']:<30}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{fmt(s['schema']):<8}{r['broken_link_count']:<8}")
    print(dashboard_note)
```

Change to:

```python
    print(f"\n{'Domain':<30}{'Overall':<8}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Schema':<8}{'Broken':<8}")
    for r in site_reports:
        s = r["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"{r['domain']:<30}{fmt(s['overall']):<8}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{fmt(s['schema']):<8}{r['broken_link_count']:<8}")
    print(dashboard_note)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_run_audit.py -v`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add run_audit.py tests/test_run_audit.py
git commit -m "Add Overall column to CLI summary output"
```

---

### Task 3: Surface `overall` in the web API

**Files:**
- Modify: `web/backend/db_queries.py`
- Test: `tests/test_db_queries.py`

**Interfaces:**
- Consumes: `parsed.get("overall")` from persisted `result_json` (Task 1).
- Produces: `list_sites_with_latest_scores`'s returned `scores` dict gains an `overall` key.
  Consumed by Task 4's frontend types.

- [ ] **Step 1: Update the two existing full-dict-equality assertions, then add a new test**

In `tests/test_db_queries.py`, `test_list_sites_with_latest_scores_includes_unaudited_sites`
currently asserts:

```python
    assert audited["scores"] == {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": None}
```
```python
    assert unaudited["scores"] == {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None}
```

Change these two lines (and only these two lines) to:

```python
    # seeded_db's stored result_json predates the "overall" field too -- confirms
    # parsed.get("overall") degrades gracefully to None, same as "schema" already does.
    assert audited["scores"] == {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": None, "overall": None}
```
```python
    assert unaudited["scores"] == {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None, "overall": None}
```

Then append this new test:

```python
def test_list_sites_with_latest_scores_includes_overall_when_present(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": 85.0, "overall": 92.5,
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

    assert results[0]["scores"]["overall"] == 92.5
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_db_queries.py -v`
Expected: FAIL — the two updated assertions fail (missing `overall` key in actual output),
and the new test fails (new field not implemented yet)

- [ ] **Step 3: Write the implementation**

In `web/backend/db_queries.py`'s `list_sites_with_latest_scores`, change the unaudited-site
default block's `scores` literal from:

```python
                    "scores": {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None},
```

to:

```python
                    "scores": {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None, "overall": None},
```

and the audited-site block from:

```python
                "scores": {
                    "performance": row["performance_score"],
                    "seo": row["seo_score"],
                    "ai_readiness": row["ai_readiness_score"],
                    "ui_ux": parsed.get("ui_ux"),
                    "policy": parsed.get("policy"),
                    "schema": parsed.get("schema"),
                },
```

to:

```python
                "scores": {
                    "performance": row["performance_score"],
                    "seo": row["seo_score"],
                    "ai_readiness": row["ai_readiness_score"],
                    "ui_ux": parsed.get("ui_ux"),
                    "policy": parsed.get("policy"),
                    "schema": parsed.get("schema"),
                    "overall": parsed.get("overall"),
                },
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_db_queries.py -v`
Expected: all passed (existing tests updated and passing + 1 new)

- [ ] **Step 5: Commit**

```bash
git add web/backend/db_queries.py tests/test_db_queries.py
git commit -m "Surface overall composite score in the web API"
```

---

### Task 4: Frontend types

**Files:**
- Modify: `web/frontend/src/api.ts`

**Interfaces:**
- Produces: `SiteScores.overall: number | null` — consumed by Tasks 6-7.

- [ ] **Step 1: In `web/frontend/src/api.ts`, change `SiteScores` from**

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

to:

```typescript
export interface SiteScores {
  performance: number | null
  seo: number | null
  ai_readiness: number | null
  ui_ux: number | null
  policy: number | null
  schema: number | null
  overall: number | null
}
```

- [ ] **Step 2: Verify it compiles**

Run: `cd web/frontend && npx tsc --noEmit`
Expected: no errors

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/api.ts
git commit -m "Add overall field to SiteScores type"
```

---

### Task 5: `Badge` gains an optional `size` prop

**Files:**
- Modify: `web/frontend/src/components/Badge.tsx`

**Interfaces:**
- Produces: `Badge`'s `size?: 'sm' | 'lg'` prop (default `'sm'`, matching every current
  call site's unchanged appearance). Consumed by Tasks 6-7 for the emphasized Overall badge.

- [ ] **Step 1: Replace the full contents of `web/frontend/src/components/Badge.tsx`**

```tsx
interface Props {
  value: number | null
  size?: 'sm' | 'lg'
}

export default function Badge({ value, size = 'sm' }: Props) {
  const sizeClass = size === 'lg' ? 'px-3 py-1 text-lg' : 'px-2.5 py-0.5 text-sm'
  if (value === null || value === undefined) {
    return <span className={`rounded-md bg-slate-100 font-semibold text-slate-500 ${sizeClass}`}>N/A</span>
  }
  const cls =
    value >= 80 ? 'bg-emerald-100 text-emerald-700' :
    value >= 50 ? 'bg-amber-100 text-amber-700' :
    'bg-red-100 text-red-700'
  return <span className={`rounded-md font-semibold ${sizeClass} ${cls}`}>{value.toFixed(0)}</span>
}
```

- [ ] **Step 2: Verify the build succeeds**

Run: `cd web/frontend && npm run build`
Expected: succeeds — every existing `<Badge value={...} />` call site (none pass `size`)
renders identically to before, since `size` defaults to `'sm'` which reproduces the
original `px-2.5 py-0.5 text-sm` classes exactly.

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/components/Badge.tsx
git commit -m "Add optional size prop to Badge for the emphasized Overall score"
```

---

### Task 6: Overview page — Overall row + default sort

**Files:**
- Modify: `web/frontend/src/pages/Overview.tsx`

**Interfaces:**
- Consumes: `SiteScores.overall` (Task 4), `Badge`'s `size` prop (Task 5).

- [ ] **Step 1: Change the default sort key**

Change:

```tsx
  const [sortKey, setSortKey] = useState<SortKey>('domain')
```

to:

```tsx
  const [sortKey, setSortKey] = useState<SortKey>('overall')
```

(The existing sort comparator already handles this correctly — for any non-`'domain'` key it
does `bv - av`, i.e. descending, so this alone makes Overview open ranked best-to-worst by
default. No comparator change needed.)

- [ ] **Step 2: Add `'overall'` to the sort button list**

Change:

```tsx
  const sortKeys: SortKey[] = ['domain', 'performance', 'seo', 'ai_readiness', 'ui_ux', 'policy', 'schema']
```

to:

```tsx
  const sortKeys: SortKey[] = ['overall', 'domain', 'performance', 'seo', 'ai_readiness', 'ui_ux', 'policy', 'schema']
```

- [ ] **Step 3: Add an emphasized Overall row to each site card**

Change:

```tsx
              <h2 className="text-base font-semibold text-slate-900">{site.display_name}</h2>
              <p className="mb-3 text-sm text-slate-500">{site.domain}</p>
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Performance</span><Badge value={site.scores.performance} /></div>
```

to:

```tsx
              <h2 className="text-base font-semibold text-slate-900">{site.display_name}</h2>
              <p className="mb-3 text-sm text-slate-500">{site.domain}</p>
              <div className="mb-3 flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="text-sm font-semibold text-slate-700">Overall</span>
                <Badge value={site.scores.overall} size="lg" />
              </div>
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Performance</span><Badge value={site.scores.performance} /></div>
```

(Everything else in the card — the Performance/SEO/AI Readiness/UI-UX/Policy/Schema rows,
the "Last run" footer — is unchanged.)

- [ ] **Step 4: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 5: Commit**

```bash
git add web/frontend/src/pages/Overview.tsx
git commit -m "Show Overall score prominently on Overview, default sort by it"
```

---

### Task 7: `ReportSections.tsx` — Overall row

**Files:**
- Modify: `web/frontend/src/components/ReportSections.tsx`

**Interfaces:**
- Consumes: `report.overall` (Task 1's persisted field), `Badge`'s `size` prop (Task 5).
  Used by both `SiteDetail.tsx` and `ScoreSite.tsx` — neither needs any change, both already
  pass `report` through to `ReportSections` generically.

- [ ] **Step 1: Add an emphasized Overall row above the score grid**

Change:

```tsx
      <Card>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Performance</span><Badge value={report.performance} /></div>
```

to:

```tsx
      <Card>
        <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-4">
          <span className="text-base font-semibold text-slate-700">Overall Health Score</span>
          <Badge value={report.overall} size="lg" />
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Performance</span><Badge value={report.performance} /></div>
```

(Everything below — the SEO/AI Readiness/UI-UX/Policy/Schema badges in the grid, and every
other section in the file — is unchanged.)

- [ ] **Step 2: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/components/ReportSections.tsx
git commit -m "Add emphasized Overall Health Score row to ReportSections"
```

---

### Task 8: README documentation

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Append a "## Overall health score" section**

Add after the existing "## Structured data (schema.org) checking" section:

```markdown
## Overall health score

Every audit also computes a single **Overall** score (0-100) summarizing the 6 per-category
scores above, shown prominently on both the Overview page and each site's report:

| Category | Weight |
|---|---|
| SEO | 25% |
| Performance | 20% |
| Policy | 15% |
| AI Readiness | 15% |
| UI/UX | 15% |
| Schema | 10% |

If Performance is unavailable (no `PAGESPEED_API_KEY` configured), the weighted average is
computed over the remaining 5 categories with their weights renormalized to sum to 100% — a
site is never penalized for a score this tool wasn't configured to compute.

**This is not a Google ranking signal or a prediction of search performance.** It's a
prioritization aid to help you see, at a glance, which of your sites need attention most —
the individual findings on each category matter more than the single number. Overview sorts
by Overall by default.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document the overall composite health score and its weights"
```

---

### Task 9: Live smoke test

- [ ] **Step 1: Run the full test suite**

Run: `pytest -v`
Expected: all tests pass (all prior sub-project tests + all composite-score tests from
Tasks 1-3)

- [ ] **Step 2: Build the frontend**

Run: `cd web/frontend && npm run build`
Expected: build succeeds

- [ ] **Step 3: Start the backend**

```bash
source venv/bin/activate
nohup uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 > /tmp/overall_smoke.log 2>&1 &
sleep 2
```

- [ ] **Step 4: Run a real audit against a small, stable public site**

Reuse the ad-hoc-scoring endpoint against `https://example.com`, same as every prior
sub-project's live smoke test.

```bash
RUN_ID=$(curl -s -X POST http://127.0.0.1:8000/api/adhoc/run -H "Content-Type: application/json" -d '{"url": "example.com"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['run_id'])")
curl -s -N "http://127.0.0.1:8000/api/runs/$RUN_ID/stream" --max-time 60
```

Confirm the stream ends with a `done` event and exit code `0`. Then:

```bash
curl -s http://127.0.0.1:8000/api/adhoc/history | python3 -m json.tool
```

Confirm the entry for `example.com` has a non-null `"overall"` in its `report`, and by hand
verify it's a sensible weighted blend of that report's other scores (example.com has no
`PAGESPEED_API_KEY`-driven `performance` data in most dev environments — confirm the
renormalization branch produced a sane 0-100 number either way, not `None` and not an
obviously wrong value like 0 or a number outside 0-100).

- [ ] **Step 5: Visual check**

Using Playwright (a throwaway Python script, same approach as prior sub-projects' final
smoke tests), open `/` (Overview) and confirm: sites are sorted by Overall by default (the
"Overall" sort button is highlighted as active), each card shows an emphasized Overall badge
above the per-category breakdown. Then open `/score` and confirm the just-completed
`example.com` run's report shows the "Overall Health Score" row at the top of
`ReportSections`. Screenshot both and read the screenshots with your Read tool to visually
confirm the emphasized styling (larger badge, divider line) actually renders as intended,
not just present in the DOM.

- [ ] **Step 6: Stop the server**

```bash
lsof -ti:8000 -sTCP:LISTEN | xargs -r kill
```

- [ ] **Step 7: If everything passed, there's nothing further to commit**

This task is verification-only unless a step found something to fix, in which case commit
that fix with a clear message.
