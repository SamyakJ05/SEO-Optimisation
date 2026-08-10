# Composite Health Score — Design Spec

Date: 2026-08-11
Status: Approved for implementation

## Purpose

Second of five sub-projects requested in one ask, inspired by comparing against OpenSEO and
Claude SEO: schema.org checking (done, merged) → **composite health score (this spec)** →
pre-flight doctor check → Docker packaging → keyword discovery. Adds a single weighted 0-100
`overall` score summarizing the 6 existing per-category scores (`performance`, `seo`,
`ai_readiness`, `ui_ux`, `policy`, `schema`), matching the "one headline number, details
below" pattern Claude SEO uses — explicitly framed as a prioritization aid, not a Google
ranking signal.

## Confirmed decisions

- **New field, `scores.overall`**, computed in `src/report.py`, riding the same JSON-blob
  persistence pattern `ui_ux`/`policy`/`schema` already use. No database migration.
- **Weights**: SEO 25%, Performance 20%, Policy 15%, AI Readiness 15%, UI/UX 15%, Schema 10%.
- **Missing-data handling**: `performance` is `None` when `PAGESPEED_API_KEY` isn't
  configured. `overall` is a weighted average over only the AVAILABLE dimensions, with
  weights renormalized to sum to 100% among what's present — a site is never penalized for a
  score this tool wasn't configured to compute.
- **Overview's default sort changes from `domain` to `overall`**, so the page naturally
  ranks sites best-to-worst — the standard "health score" UX pattern.
- **Explicit disclaimer** in both the UI and README: this is not a Google ranking signal or
  a prediction of search performance — it's a prioritization aid; the underlying findings
  matter more than the single number (directly following Claude SEO's own framing, since
  it's the right caution to give here regardless of source).

## Scoring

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

In practice only `performance` can be `None` today (every other category's score function
always returns a float), but the function handles the fully-general case (any subset
missing, or all missing → `None`) rather than hardcoding "performance is the only one that
can be absent."

## Wiring

- `src/report.py`: new `score_overall(scores: dict) -> float | None` function; called at the
  end of `build_site_report` after the existing 6 scores are computed, added as
  `scores["overall"]`.
- `run_audit.py`: `build_result_json` needs no change (the whole `scores` dict, including the
  new key, is already merged into `result_json` via the existing `report["scores"] | {...}`
  expression). CLI summary table gets an `Overall` column, leading the row (right after
  Domain, before the per-category columns) in both the `--adhoc-url` and normal print paths.
- `web/backend/db_queries.py`: `list_sites_with_latest_scores` adds
  `"overall": parsed.get("overall")` to both the audited-site and unaudited-default score
  dicts (same `.get()`-for-backward-compatibility pattern every prior score addition used).
- Frontend: `SiteScores` gains `overall: number | null`. Overview's card layout shows
  "Overall" first, visually emphasized (larger text / bolder than the other rows) above the
  existing per-category breakdown, and its default `sortKey` changes from `'domain'` to
  `'overall'`. `ReportSections`' score grid also gains an `Overall` badge, shown first.
- README gets the disclaimer paragraph plus the weight table.

## Testing

- `src/report.py` — unit tests for `score_overall`: all 6 present, `performance` missing
  (renormalized correctly), a full end-to-end `build_site_report` test confirming
  `scores["overall"]` is present and correctly computed from the other 5 real scores it
  produces.
- `web/backend/db_queries.py` — extend the existing score-shape tests with an `overall` case,
  including the backward-compatibility case (old row predating this field → `None`).
- No live network calls, no live Playwright/subprocess calls — matches every prior
  sub-project's testing approach.

## Out of scope

- User-configurable weights (fixed constants for now — revisit only if requested).
- A dedicated visual gauge/chart component for the overall score (reuses the existing
  `Badge` component, just emphasized via layout/typography, not a new component).
- Changing what any of the 6 underlying category scores measure — this is purely a
  derived summary of scores that already exist.
