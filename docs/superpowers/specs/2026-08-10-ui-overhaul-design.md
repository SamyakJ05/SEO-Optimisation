# UI Overhaul — Design Spec

Date: 2026-08-10
Status: Approved for implementation

## Purpose

First of two sub-projects requested in one ask ("improve the UI to be a real product, and
add ad-hoc website scoring"): **UI overhaul (this spec)** → ad-hoc website scoring. Current
frontend (6 pages, ~600 lines) uses a single hand-rolled `index.css` with no design system —
functional but visually flat. This pass makes it read as a real product: consistent visual
language, proper typography/spacing/color system, polished components — with zero behavior
changes. UI-first ordering (confirmed) so the next sub-project's new page is built directly
in the new system instead of needing a second restyle pass.

## Confirmed decisions

- **Tailwind CSS**, replacing the hand-rolled `index.css`. Utility-first, fast to reach a
  consistent polished look, well-supported in Vite, no heavier component-library dependency
  needed at this app's size.
- **Theme**: clean modern SaaS dashboard. Indigo-600 primary accent, slate neutral scale,
  white cards on a slate-50 page background, dark slate-900 sidebar (kept, refined from the
  current dark sidebar). Semantic score-badge colors (green/amber/red/gray) preserved,
  restyled with Tailwind tokens.
- **Light-only, no dark mode** — deferred, not designed against now (avoids doubling the
  design surface). Tailwind's `dark:` variant isn't used anywhere in this pass, so adding it
  later is additive, not a rework.
- **Desktop-first, no dedicated mobile nav** — this is an internal tool; the existing fixed
  sidebar + scrollable content layout is kept, just restyled. No hamburger menu, no
  breakpoint-driven layout changes.
- **Pure visual pass** — no new pages, no behavior changes, no new API calls. Every existing
  page keeps its current data flow, state, and interactions; only markup/classes change.

## Visual system

- **Color**: `indigo-600` primary (buttons, active nav link, links, focus rings).
  `slate-50` page background, `white` cards, `slate-200` borders, `slate-900` headings,
  `slate-500`/`slate-600` secondary text. Sidebar stays `slate-900` background with
  `slate-300`/`white` text, `indigo-600` (or `slate-700`) active-link highlight.
  Score badges: `emerald-100`/`emerald-700` (green), `amber-100`/`amber-700` (amber),
  `red-100`/`red-700` (red), `slate-100`/`slate-500` (N/A) — same semantic mapping as today,
  restyled.
- **Typography**: Tailwind's default system font stack. Page titles `text-2xl font-semibold
  text-slate-900`. Section headings `text-lg font-semibold`. Body `text-sm text-slate-700`.
  Secondary/meta text `text-sm text-slate-500`.
- **Cards**: `rounded-xl border border-slate-200 bg-white shadow-sm p-6`.
- **Buttons**: primary = `bg-indigo-600 text-white hover:bg-indigo-700 rounded-lg px-4 py-2
  text-sm font-medium`; secondary = `border border-slate-300 text-slate-700 hover:bg-slate-50
  rounded-lg px-4 py-2 text-sm font-medium`.
- **Tables**: `border border-slate-200 rounded-lg overflow-hidden`, header row
  `bg-slate-50 text-slate-600 text-xs font-medium uppercase tracking-wide`, body rows
  `divide-y divide-slate-200`, hover `hover:bg-slate-50`.

## New shared components (`web/frontend/src/components/`)

- **`Button.tsx`** — `variant: 'primary' | 'secondary'`, wraps a `<button>`, forwards
  `onClick`/`disabled`/`children`. Replaces ad-hoc `<button>` elements across pages.
- **`Card.tsx`** — simple wrapper div with the card styling above, `children` +
  optional `className` passthrough.
- **`PageHeader.tsx`** — `title: string`, optional `action?: React.ReactNode` slot
  (renders a right-aligned action, e.g. the "Run Audit" button on Overview).
- **`Badge.tsx`** — renamed from the existing `ScoreBadge.tsx`, same prop interface
  (score value → color-coded badge), restyled with the new token colors. All existing
  import sites (`ScoreBadge`) get updated to the new name and path.
- **`TrendChart.tsx`** — kept as-is functionally (recharts logic unchanged), only its
  container `div` gets the new `Card` styling wrapped around it where it's used.

## Per-page treatment

Every page's JSX gets rewritten to use the new components and Tailwind utility classes in
place of the old CSS classes (`scorecard`, `badge-green`, `page-header`, etc. — all removed
from `index.css` as pages migrate off them). No page's data-fetching, state, or routing
logic changes.

- **Overview.tsx** — site cards in a responsive grid (`grid grid-cols-1 md:grid-cols-2
  lg:grid-cols-3 gap-4`), each card using `Card` + `Badge` for scores, `PageHeader` with the
  "Run Audit" button as its action slot.
- **SiteDetail.tsx** — page header with domain name, score summary in a `Card`, history
  table restyled, `TrendChart` wrapped in a `Card`.
- **SiteAudit.tsx** — restyled form/detail layout, `Card` wrapping the audit report sections.
- **Trends.tsx** — chart(s) wrapped in `Card`, restyled selector controls with the new
  `Button`/form-input styling.
- **Schedule.tsx** — table restyled per the table system above, `Badge`-style status
  indicators kept, form inputs (checkbox/select/time) get consistent Tailwind form styling.
- **Competitive.tsx** — same table restyling, `Button` for "Run Competitive Data",
  `Card` per site block, empty-state text restyled (`text-sm text-slate-500`).
- **App.tsx** (sidebar/nav) — sidebar restyled per the color system above; active/hover
  states via Tailwind rather than the current custom `.sidebar a.active` CSS.

## Technical migration

1. Add `tailwindcss`, `postcss`, `autoprefixer` as dev dependencies; `npx tailwindcss init -p`
   to generate `tailwind.config.js`/`postcss.config.js`; set `content` in the Tailwind config
   to `web/frontend/index.html` and `web/frontend/src/**/*.{ts,tsx}`.
2. Replace `web/frontend/src/index.css`'s contents with the three Tailwind directives
   (`@tailwind base; @tailwind components; @tailwind utilities;`) plus any minimal global
   reset Tailwind's preflight doesn't already cover (there shouldn't be any — Tailwind's
   preflight subsumes the current `* { box-sizing: border-box }` / `body { margin: 0 }`
   rules).
3. Build the four new/renamed shared components first, since every page consumes them.
4. Migrate pages one at a time (each is independently testable/reviewable), removing that
   page's old custom classes from `index.css` as its migration lands, until `index.css`
   contains only the Tailwind directives.
5. Verify with `npm run build` after each page (TypeScript + Vite build catches broken
   imports/props immediately) and a manual visual check in the browser.

## Testing

This codebase has no frontend test runner (confirmed: no jest/vitest, verified via prior
sub-projects' smoke tests) — verification is `npm run build` (TypeScript compiles, Vite
bundles) plus a live visual smoke test: start the backend, open each of the 6 pages in a
browser, confirm no console errors and that data renders identically to before (same scores,
same table rows, same interactions — only appearance differs).

## Out of scope

- Dark mode (deferred, per confirmed decision).
- Mobile-responsive navigation (desktop-first, internal tool).
- Any new page, route, or API call — that's the next sub-project (ad-hoc website scoring).
- Component library adoption (Radix/shadcn/etc.) — plain Tailwind utilities are sufficient
  at this app's size; revisit only if the component count grows substantially.
- Animation/motion polish beyond Tailwind's default `transition`/`hover` utilities.
