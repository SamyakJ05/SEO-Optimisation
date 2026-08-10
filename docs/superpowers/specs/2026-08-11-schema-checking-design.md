# Schema.org / JSON-LD Structured-Data Checking — Design Spec

Date: 2026-08-11
Status: Approved for implementation

## Purpose

First of five sub-projects requested in one ask, inspired by a comparison against two other
SEO tools (OpenSEO, Claude SEO): **schema.org checking (this spec)** → composite health
score → pre-flight doctor check → Docker packaging → keyword discovery. MCP server explicitly
deferred to later, not part of this sequence.

`src/seo_checks.py`'s `extract_seo_data` already parses every `<script type="application/
ld+json">` block on a page into `json_ld: list[{"raw", "parsed", "error"}]`, and `score_seo`
already docks 10 points if any block has a JSON parse error — but nothing validates the
*content* of valid JSON-LD against schema.org's expectations for the type it declares. This
adds that: a new scored dimension plus a per-site list of detected structured-data types and
what's missing from each.

## Confirmed decisions

- **New module**, `src/schema_checks.py`, following this codebase's one-module-per-concern
  pattern (`ai_readiness.py`, `seo_checks.py`, `policy_checks.py`).
- **Curated scope, not full schema.org validation.** Schema.org has thousands of types; this
  checks 8 common ones relevant to the business/marketing sites this tool targets:
  `Organization`, `WebSite`, `WebPage`, `BreadcrumbList`, `Article`/`BlogPosting`/
  `NewsArticle` (treated as one family), `Product`, `FAQPage`, `LocalBusiness` (plus a small
  set of common subtypes — `Restaurant`, `Store`, `ProfessionalService` — mapped to the same
  requirement set via an explicit alias table, not pattern matching).
- **Framed as "structured-data completeness," not "Google rich-result eligibility."**
  Required/recommended property lists are schema.org's own core properties for each type —
  deliberately not claimed to mirror Google's rich-results documentation, which is Google's
  call and changes over time.
- **New scored dimension, `schema`**, added alongside the existing five (`performance`,
  `seo`, `ai_readiness`, `ui_ux`, `policy`). No database migration needed — confirmed
  `ui_ux`/`policy` scores are already *not* dedicated `audit_runs` columns; they ride inside
  the JSON blob (`result_json`) and get pulled out via `parsed.get(...)` in
  `web/backend/db_queries.py`. `schema` follows the identical pattern.
- **`@graph` and multi-root JSON-LD supported.** Real-world CMS output commonly wraps
  multiple entities in a top-level `@graph` array, or emits multiple root-level JSON objects.
  Both get flattened into one flat list of entities before checking — a checker that only
  handles the single-flat-object case would silently see nothing on a large share of real
  sites.
- **No structured data present is a mild penalty, not a failure.** Structured data is
  optional-but-recommended, not mandatory — absence scores 60 (encourages adding it, isn't
  punitive), distinct from a genuinely broken/incomplete block.

## Scoring

`score_schema(json_ld: list[dict]) -> float`, called once per crawled page (same per-page-
then-averaged pattern `score_seo`/`score_ui_ux` already use):

- No JSON-LD blocks on the page at all → **60.0** flat, no further deductions.
- Otherwise, start at 100 and deduct:
  - Each block with a JSON parse error (already detected by `extract_seo_data`): **-15**
  - Each entity whose `@type` isn't in the curated set (present, valid JSON, just an
    unrecognized/uncommon type): **-10**
  - Each entity of a recognized type, per **missing required** property: **-15**
  - Each entity of a recognized type, per **missing recommended** property: **-5**
- Floor at 0, same rounding convention (`round(x, 1)`) as every other score function.

## Requirements table (schema.org core properties, not Google-specific)

| Type | Required | Recommended |
|---|---|---|
| `Organization` | `name`, `url` | `logo`, `sameAs`, `contactPoint` |
| `WebSite` | `name`, `url` | `potentialAction` |
| `WebPage` | `name` | `description`, `url` |
| `BreadcrumbList` | `itemListElement` | — |
| `Article` / `BlogPosting` / `NewsArticle` | `headline`, `datePublished` | `author`, `image`, `dateModified` |
| `Product` | `name` | `image`, `description`, `offers`, `aggregateRating`, `review` |
| `FAQPage` | `mainEntity` | — |
| `LocalBusiness` (+ `Restaurant`, `Store`, `ProfessionalService`) | `name`, `address` | `telephone`, `openingHours`, `geo` |

`@type` may be a JSON-LD array (multi-typed entities) — check each listed type against the
table and use the first match found.

## Data flow

- `extract_schema_entities(json_ld) -> list[dict]` — flattens `@graph`/multi-root forms,
  returns `{"type": str | list | None, "properties": dict}` per entity.
- `check_schema_entities(entities) -> list[dict]` — per entity,
  `{"type": ..., "recognized": bool, "missing_required": [...], "missing_recommended": [...]}`.
- `score_schema(json_ld) -> float` — the scoring function above.
- `src/report.py`'s `build_site_report`: computes `schema` per-page (averaged into
  `scores["schema"]`, matching `seo`/`ui_ux`), and aggregates `schema_result` — the full list
  of entity check-results from **every** crawled page (not just page one) — into the report,
  matching how `broken_links`/`policy_matches` already aggregate across all pages rather than
  just reporting page one.

## Backend wiring

- `run_audit.py`'s `build_result_json`: add `"schema_result": report["schema_result"]` to the
  merged dict that becomes `result_json` (same place `ai_result`/`policy_matches` already are).
- `web/backend/db_queries.py`:
  - `list_sites_with_latest_scores`: add `"schema": parsed.get("schema")` to the returned
    `scores` dict, matching the existing `ui_ux`/`policy` lines exactly.
  - `list_all_issues`: surface entities with `missing_required` properties as a new issue
    type, `schema_missing_required`, severity `important` (same severity tier as
    `broken_link`) — e.g. `Product missing required property: name`. Mere absence of
    structured data is *not* surfaced as a discrete issue (matches how "no title tag" isn't
    either — it's a score deduction, not a listed issue).
- `templates/dashboard.html.j2` needs **no change** — it already iterates `site.scores.items()`
  generically, so a new `schema` key appears automatically.

## Frontend wiring

- `web/frontend/src/api.ts`: `SiteScores` gains `schema: number | null`.
- `Overview.tsx`: `schema` added to the sort-by button list and each site card's score rows.
- `ReportSections.tsx`: score-badges grid gains a `Schema` entry; new "Structured Data" `Card`
  section listing each detected entity's type and any missing required/recommended
  properties (or an empty-state message if no JSON-LD was found on any crawled page).
- `SiteAudit.tsx` needs no code change — it already renders whatever `list_all_issues`
  returns generically by `type`/`severity`/`detail`.

## Testing

- `src/schema_checks.py` — pure-function unit tests: `extract_schema_entities` against
  flat objects, `@graph`-wrapped objects, and multi-root JSON; `check_schema_entities`
  against each curated type with complete/incomplete properties and an unrecognized type;
  `score_schema` across no-JSON-LD, parse-error, unrecognized-type, and missing-property
  cases, matching this codebase's existing scoring-function test style
  (`tests/test_report.py`).
- `src/report.py` — `build_site_report` test confirming `scores["schema"]` and
  `schema_result` are present and correctly averaged/aggregated across a multi-page crawl.
- `web/backend/db_queries.py` — extend existing `list_sites_with_latest_scores`/
  `list_all_issues` tests with a `schema`/`schema_missing_required` case each.
- No live network calls, no live Playwright/subprocess calls — matches every other
  sub-project's testing approach in this codebase.

## Out of scope

- Full schema.org type coverage beyond the curated 8 (+3 LocalBusiness aliases).
- Google-specific rich-result eligibility rules (deliberately not claimed).
- Microdata/RDFa structured-data formats — JSON-LD only, matching what `extract_seo_data`
  already extracts.
- Auto-fixing or generating suggested JSON-LD — detection and scoring only.
- Any change to how configured sites are crawled — this only adds a new dimension to the
  existing per-page data already being extracted.
