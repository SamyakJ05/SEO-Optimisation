# Keyword Discovery — Design Spec

Date: 2026-08-11
Status: Approved for implementation

## Purpose

Fifth and final sub-project requested in one ask, inspired by comparing against OpenSEO and
Claude SEO: schema.org checking (done, merged) → composite health score (done, merged) →
pre-flight doctor check (done, merged) → Docker packaging (done, merged) → **keyword
discovery (this spec)**. (MCP server was explicitly deferred by the user and is not part of
this sequence.)

Flow B (DataForSEO) already ships rank tracking and keyword gap analysis, but both require
already knowing which keywords matter — rank tracking checks positions for a curated list
(`target_keywords`), keyword gap shows what competitors rank for that the site doesn't.
Neither answers "what keywords should this site even be trying to target in the first
place?" Keyword discovery closes that gap: given the site's existing `target_keywords` as
seeds, DataForSEO's keyword-ideas endpoint returns related keyword opportunities with
search volume and competition level.

## Confirmed decisions

- **Seed source: reuse `target_keywords`**, the config field already used for rank
  tracking. No new YAML field — `target_keywords` becomes double-duty: "track my rank for
  these" AND "find more keywords like these." Read via `site.get("target_keywords") or []`,
  same accessor `api_flow_b_run` already uses for rank tracking.
- **Bundled into the existing Flow B run**, not a separate action/endpoint. One
  paid-confirm click (`POST /api/flow-b/run/{domain}`) already fetches rank tracking +
  keyword gap + backlinks together, all stamped with the same `checked_at`; keyword ideas
  becomes a fourth data type fetched in that same call, following the exact pattern the
  other three already use end to end (fetch function in `src/dataforseo.py` → persist
  function in `web/backend/flowb_queries.py` → wired into `api_flow_b_run` → surfaced via
  `get_latest_snapshot`/`api_flow_b_history` → rendered in `Competitive.tsx`).
- **Minimal per-idea fields**: `keyword`, `search_volume`, `competition_level` — matches
  the existing minimal-field philosophy (`keyword_ranks` stores just `keyword`+`position`,
  `keyword_gaps` just `keyword`+`competitor_position`).
- **Cost modeled as a flat per-call constant** (`KEYWORD_IDEAS_COST_PER_CALL`), not
  per-seed-keyword — DataForSEO Labs' `keyword_ideas` endpoint is billed per task call
  regardless of how many seed keywords are passed (up to its own limits), unlike rank
  tracking's per-keyword SERP lookups. Carries the same "approximate placeholder, correct
  once real account pricing is known" caveat `src/dataforseo.py`'s module docstring already
  states for its other three cost constants — not a new limitation, same existing one.

## Data flow

1. `src/dataforseo.py` — new `fetch_keyword_ideas(seed_keywords: list[str], login: str,
   password: str) -> list[dict] | None`. Empty seed list → `[]` immediately (matches
   `fetch_rank_tracking`'s and `fetch_keyword_gap`'s existing empty-input short-circuit).
   Calls `dataforseo_labs/google/keyword_ideas/live` with
   `{"keywords": seed_keywords, "location_code": LOCATION_CODE_US, "language_code":
   LANGUAGE_CODE_EN}`. Parses each result item defensively (`.get()` chains, matching the
   existing three fetchers' defensive parsing of an API that's "never exercised against a
   live account"): `keyword = item.get("keyword")`, `keyword_info = item.get("keyword_info")
   or {}`, `search_volume = keyword_info.get("search_volume")`, `competition_level =
   keyword_info.get("competition_level")`. Total request failure → `None` (not `[]`) — same
   "best-effort, no data type aborts the rest of a Flow B run" contract the module docstring
   already states.
2. `src/db.py` — new `KEYWORD_IDEAS_SCHEMA`:
   ```sql
   CREATE TABLE IF NOT EXISTS keyword_ideas (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       domain TEXT NOT NULL,
       keyword TEXT NOT NULL,
       search_volume INTEGER,
       competition_level TEXT,
       checked_at TEXT NOT NULL
   );
   ```
   Same append-only, `checked_at`-stamped shape as `keyword_ranks`/`keyword_gaps`. Added to
   `init_db`'s executed schema list alongside the other three.
3. `web/backend/flowb_queries.py` — new `persist_keyword_ideas(db_path, domain, results,
   checked_at) -> None`, identical structure to `persist_keyword_gap`. `get_latest_snapshot`
   gains a `keyword_ideas` key computed the same way as `keyword_gap`'s (MAX(checked_at) for
   this domain, then fetch all rows stamped with that timestamp) and folds into the same
   `last_checked_at` max-of-all-timestamps computation.
4. `web/backend/main.py`:
   - `api_flow_b_estimate` — cost total gains `+ dataforseo.KEYWORD_IDEAS_COST_PER_CALL`
     (only if `target_keywords` is non-empty, matching the "no cost for data you're not
     fetching" logic already implicit in the other three terms); response body unchanged in
     shape (still `estimated_cost_usd`/`keyword_count`/`competitor_count` — no new field
     needed since keyword ideas reuses `keyword_count`, already shown).
   - `api_flow_b_run` — after the existing three fetch+persist blocks, add: fetch keyword
     ideas using the same `target_keywords` already loaded for rank tracking, persist if
     non-empty, include in the response dict as `"keyword_ideas": keyword_ideas`.
5. Frontend:
   - `web/frontend/src/api.ts` — new `KeywordIdeaResult { keyword: string; search_volume:
     number | null; competition_level: string | null }`; `FlowBSnapshot` gains
     `keyword_ideas: KeywordIdeaResult[] | null`.
   - `web/frontend/src/pages/Competitive.tsx` — new "Keyword ideas" section per site card,
     positioned after "Keyword gap" and before "Backlinks" (rank tracking → keyword gap →
     keyword ideas → backlinks: existing-keyword performance, then competitor-informed
     gaps, then net-new opportunities, then authority signal — a natural progression from
     "what you're tracking" to "what you're missing"). Table columns: Keyword, Search
     volume, Competition — same table styling/empty-state pattern
     (`snapshot?.keyword_ideas?.length ? <table> : <p>No data yet.</p>`) every other section
     already uses.

## Testing

- `src/dataforseo.py` — unit tests for `fetch_keyword_ideas`: mocked `requests.post`
  (success with multiple ideas, empty seed list → `[]` without a network call, total
  request failure → `None`), following the exact mocking pattern `tests/test_dataforseo.py`
  already uses for `fetch_rank_tracking`/`fetch_keyword_gap`/`fetch_backlinks_summary`.
- `src/db.py` — schema test confirming `keyword_ideas` table is created by `init_db`,
  matching the existing per-table schema tests.
- `web/backend/flowb_queries.py` — persist + read-back test for `persist_keyword_ideas` and
  `get_latest_snapshot`'s new `keyword_ideas` key, including the no-data-yet case
  (`keyword_ideas: None` when nothing's been persisted) and the backward-compatibility case
  matching every prior score/field addition's convention.
- `web/backend/main.py` — extend the existing Flow B endpoint tests (`api_flow_b_estimate`,
  `api_flow_b_run`) to cover the new cost line item and the new response field, mocking
  `dataforseo.fetch_keyword_ideas` the same way the other three fetches are already mocked
  in those tests.
- No live DataForSEO calls in any automated test — matches every prior sub-project's
  testing philosophy, and the existing, already-true statement in `dataforseo.py`'s module
  docstring that none of these endpoints have been exercised against a real account.
- **Live verification**: no real DataForSEO account is configured in this development
  environment (confirmed unconfigured by every `--doctor` run this session). The live check
  for this sub-project is therefore `--doctor` confirming Flow B still correctly reports
  "not configured," and a live check of the Competitive page confirming it still renders
  its existing graceful "Flow B is not configured" state — not an actual paid API call,
  since there is no way to make one safely in this environment.

## Out of scope

- No new UI for editing `target_keywords` — already editable via `config/sites.yaml`, no
  new config surface needed since keyword discovery reuses the existing field rather than
  introducing a dedicated `seed_keywords` field.
- No keyword-idea filtering, sorting, or search-within-results UI.
- No historical trend charting for keyword ideas over time — they're append-only snapshots
  like rank tracking and keyword gap, but no "compare over time" view exists for those
  either; consistent with existing scope, not a new gap introduced by this sub-project.
- No changes to how `target_keywords` is validated or how many seeds DataForSEO's endpoint
  accepts — if the API has a seed-count limit, that's an API-level constraint surfaced via
  the existing best-effort `None`-on-failure contract, not something this tool enforces
  client-side.
