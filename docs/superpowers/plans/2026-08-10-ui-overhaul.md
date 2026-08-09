# UI Overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle the entire existing React frontend (6 pages, 4 components, App shell) with
Tailwind CSS in a clean modern SaaS dashboard theme — zero behavior changes, pure visual
pass.

**Architecture:** Tailwind CSS installed via its official Vite plugin (`@tailwindcss/vite`),
replacing the hand-rolled `index.css`. Four new/renamed shared components
(`Button`, `Card`, `PageHeader`, `Badge`) get built first; every page and existing component
then gets its JSX rewritten in place to consume them plus Tailwind utility classes. No
change to any page's data-fetching, state, or routing logic.

**Tech Stack:** React 18, TypeScript, Vite, Tailwind CSS v4 (new dev dependency), recharts
(unchanged) — no other new dependencies.

## Global Constraints

- **Pure visual pass.** No task in this plan changes what data is fetched, when, or how
  state is managed — only `className` values and JSX structure change. The one narrow
  exception is called out explicitly in Task 9 (a one-character truthiness-check fix
  opportunistically bundled with that page's rewrite) — every other task must not alter
  behavior.
- **Tailwind v4 via `@tailwindcss/vite`**, not the v3 PostCSS-config approach. This means:
  no `tailwind.config.js`, no `postcss.config.js` — the plugin is registered directly in
  `vite.config.ts`, and `index.css` becomes a single `@import "tailwindcss";` line. This
  project only uses Tailwind's default color palette and spacing scale (no custom theme
  values), so v4's zero-config default is sufficient; this is a technical simplification
  over the spec's v3-era description, not a design change — the same indigo/slate palette,
  same components, same per-page treatment described there still apply.
- **Reusable literal utility strings** — copy these exact class strings verbatim in every
  task that needs them, so every page reads identically instead of each task inventing
  slightly different values:
  - Error banner: `rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700`
  - Success banner: `rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-700`
  - Empty/missing state text: `text-sm italic text-slate-400`
  - Loading text: `text-sm text-slate-500`
  - Table wrapper: `overflow-hidden rounded-lg border border-slate-200`
  - Table head row: `bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600`
  - Table body: `divide-y divide-slate-200`; row: `hover:bg-slate-50`; cell: `px-3 py-2`
- **No new runtime dependency beyond `tailwindcss` + `@tailwindcss/vite`** (dev
  dependencies only). No `clsx`/`classnames` helper — use plain template-literal
  conditionals for dynamic classes, matching this codebase's existing no-utility-library
  style.
- **Verification is `npm run build`** (TypeScript compile + Vite bundle) after every task —
  this frontend has no test runner (confirmed absent in the two prior sub-projects that
  touched it). `className` values that don't match any real Tailwind utility are not caught
  by this build — visual correctness is checked by hand in Task 10's live smoke test, the
  only task in this plan that opens a browser.
- **Intermediate tasks will look visually broken/unstyled** — Task 1 strips `index.css`
  down to just the Tailwind import immediately, before any page is migrated. This is
  expected and fine: nothing inspects the running app's appearance until Task 10; every
  other task's build still compiles because an unrecognized `className` string is not a
  TypeScript or build error.

---

### Task 1: Install Tailwind CSS

**Files:**
- Modify: `web/frontend/package.json` (via `npm install`)
- Modify: `web/frontend/vite.config.ts`
- Modify: `web/frontend/src/index.css`

**Interfaces:**
- Produces: Tailwind utility classes available in every `.tsx` file under
  `web/frontend/src/`, consumed by every subsequent task in this plan.

- [ ] **Step 1: Install the Tailwind Vite plugin**

```bash
cd web/frontend
npm install -D tailwindcss @tailwindcss/vite
```

- [ ] **Step 2: Register the plugin in `vite.config.ts`**

Replace the full contents of `web/frontend/vite.config.ts` with:

```typescript
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  build: {
    outDir: 'dist',
  },
})
```

- [ ] **Step 3: Replace `index.css`**

Replace the full contents of `web/frontend/src/index.css` (currently ~45 lines of
hand-rolled CSS classes) with:

```css
@import "tailwindcss";
```

- [ ] **Step 4: Verify the build succeeds**

Run: `cd web/frontend && npm run build`
Expected: build succeeds. The running app will look unstyled at this point (every page
still references the now-deleted CSS classes) — this is expected; nothing is verified
visually until Task 10.

- [ ] **Step 5: Commit**

```bash
git add web/frontend/package.json web/frontend/package-lock.json web/frontend/vite.config.ts web/frontend/src/index.css
git commit -m "Install Tailwind CSS v4 via the Vite plugin, strip hand-rolled index.css"
```

---

### Task 2: Shared components (Button, Card, PageHeader, Badge)

**Files:**
- Create: `web/frontend/src/components/Button.tsx`
- Create: `web/frontend/src/components/Card.tsx`
- Create: `web/frontend/src/components/PageHeader.tsx`
- Create: `web/frontend/src/components/Badge.tsx`
- Delete: `web/frontend/src/components/ScoreBadge.tsx`
- Modify: `web/frontend/src/pages/Overview.tsx` (import line + JSX tag only)
- Modify: `web/frontend/src/pages/SiteDetail.tsx` (import line + JSX tag only)

**Interfaces:**
- Produces: `Button` (`variant?: 'primary' | 'secondary'`, otherwise forwards all standard
  `<button>` props including `onClick`/`disabled`/`children`/`className`), `Card` (forwards
  all standard `<div>` props including `children`/`className`), `PageHeader`
  (`title: string`, `action?: React.ReactNode`), `Badge` (`value: number | null`, renamed
  from `ScoreBadge`, same interface). Consumed by every later task in this plan.

- [ ] **Step 1: Create `web/frontend/src/components/Button.tsx`**

```tsx
import { ButtonHTMLAttributes } from 'react'

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary'
}

export default function Button({ variant = 'primary', className = '', ...rest }: Props) {
  const base = 'rounded-lg px-4 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-60'
  const styles = variant === 'primary'
    ? 'bg-indigo-600 text-white hover:bg-indigo-700'
    : 'border border-slate-300 text-slate-700 hover:bg-slate-50'
  return <button className={`${base} ${styles} ${className}`} {...rest} />
}
```

- [ ] **Step 2: Create `web/frontend/src/components/Card.tsx`**

```tsx
import { HTMLAttributes } from 'react'

export default function Card({ className = '', ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div className={`rounded-xl border border-slate-200 bg-white p-6 shadow-sm ${className}`} {...rest} />
}
```

- [ ] **Step 3: Create `web/frontend/src/components/PageHeader.tsx`**

```tsx
import { ReactNode } from 'react'

interface Props {
  title: string
  action?: ReactNode
}

export default function PageHeader({ title, action }: Props) {
  return (
    <div className="mb-6 flex items-center justify-between">
      <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
      {action}
    </div>
  )
}
```

- [ ] **Step 4: Create `web/frontend/src/components/Badge.tsx`**

```tsx
interface Props {
  value: number | null
}

export default function Badge({ value }: Props) {
  if (value === null || value === undefined) {
    return <span className="rounded-md bg-slate-100 px-2.5 py-0.5 text-sm font-semibold text-slate-500">N/A</span>
  }
  const cls =
    value >= 80 ? 'bg-emerald-100 text-emerald-700' :
    value >= 50 ? 'bg-amber-100 text-amber-700' :
    'bg-red-100 text-red-700'
  return <span className={`rounded-md px-2.5 py-0.5 text-sm font-semibold ${cls}`}>{value.toFixed(0)}</span>
}
```

- [ ] **Step 5: Delete the old `ScoreBadge.tsx`**

```bash
git rm web/frontend/src/components/ScoreBadge.tsx
```

- [ ] **Step 6: Update the two current consumers' import lines**

In `web/frontend/src/pages/Overview.tsx`, change:
```typescript
import ScoreBadge from '../components/ScoreBadge'
```
to:
```typescript
import Badge from '../components/Badge'
```
and change every `<ScoreBadge value={...} />` usage in that file to `<Badge value={...} />`
(there are 5, one per score type) — this is the ONLY change to make in `Overview.tsx` in
this task; its layout/classes are migrated fully in Task 4.

In `web/frontend/src/pages/SiteDetail.tsx`, make the identical import + tag-name change
(5 usages) — this is the ONLY change to make in `SiteDetail.tsx` in this task; its
layout/classes are migrated fully in Task 5.

- [ ] **Step 7: Verify the build succeeds**

Run: `cd web/frontend && npm run build`
Expected: build succeeds, no TypeScript errors (in particular, no "Cannot find module
'../components/ScoreBadge'" — confirms both import sites were updated).

- [ ] **Step 8: Commit**

```bash
git add web/frontend/src/components/Button.tsx web/frontend/src/components/Card.tsx web/frontend/src/components/PageHeader.tsx web/frontend/src/components/Badge.tsx web/frontend/src/pages/Overview.tsx web/frontend/src/pages/SiteDetail.tsx
git commit -m "Add Button/Card/PageHeader components, rename ScoreBadge to Badge"
```

---

### Task 3: Migrate App.tsx (sidebar + layout shell)

**Files:**
- Modify: `web/frontend/src/App.tsx`

**Interfaces:**
- Consumes: nothing new from this plan (React Router, existing `getFlowBStatus`).

- [ ] **Step 1: Replace the full contents of `web/frontend/src/App.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Overview from './pages/Overview'
import SiteDetail from './pages/SiteDetail'
import SiteAudit from './pages/SiteAudit'
import Trends from './pages/Trends'
import SchedulePage from './pages/Schedule'
import CompetitivePage from './pages/Competitive'
import { getFlowBStatus } from './api'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 text-sm font-medium transition ${
    isActive ? 'bg-indigo-600 text-white' : 'text-slate-300 hover:bg-slate-800 hover:text-white'
  }`

export default function App() {
  const [flowBEnabled, setFlowBEnabled] = useState(false)

  useEffect(() => {
    getFlowBStatus().then((s) => setFlowBEnabled(s.enabled)).catch(() => setFlowBEnabled(false))
  }, [])

  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-slate-50">
        <nav className="flex w-56 flex-col gap-1 bg-slate-900 p-4">
          <h1 className="mb-6 px-3 text-lg font-semibold text-white">SEO Audit</h1>
          <NavLink to="/" end className={navLinkClass}>Overview</NavLink>
          <NavLink to="/audit" className={navLinkClass}>Site Audit</NavLink>
          <NavLink to="/trends" className={navLinkClass}>Trends</NavLink>
          <NavLink to="/schedule" className={navLinkClass}>Schedule</NavLink>
          {flowBEnabled && <NavLink to="/competitive" className={navLinkClass}>Competitive</NavLink>}
        </nav>
        <main className="flex-1 overflow-x-auto p-8">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/sites/:domain" element={<SiteDetail />} />
            <Route path="/audit" element={<SiteAudit />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/competitive" element={<CompetitivePage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
```

Note: every route and the Flow B nav-link gating logic is preserved exactly as-is — only
the JSX classes changed.

- [ ] **Step 2: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/App.tsx
git commit -m "Migrate App.tsx sidebar/layout to Tailwind"
```

---

### Task 4: Migrate Overview.tsx + RunAuditButton.tsx

**Files:**
- Modify: `web/frontend/src/pages/Overview.tsx`
- Modify: `web/frontend/src/components/RunAuditButton.tsx`

**Interfaces:**
- Consumes: `Badge`, `Card`, `PageHeader`, `Button` (Task 2).

- [ ] **Step 1: Replace the full contents of `web/frontend/src/pages/Overview.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { listSites, SiteSummary } from '../api'
import Badge from '../components/Badge'
import RunAuditButton from '../components/RunAuditButton'
import PageHeader from '../components/PageHeader'
import Card from '../components/Card'

type SortKey = keyof SiteSummary['scores'] | 'domain'

export default function Overview() {
  const [sites, setSites] = useState<SiteSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sortKey, setSortKey] = useState<SortKey>('domain')

  useEffect(() => {
    listSites().then(setSites).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">Failed to load sites: {error}</p>
  if (sites === null) return <p className="text-sm text-slate-500">Loading…</p>

  const sorted = [...sites].sort((a, b) => {
    if (sortKey === 'domain') return a.domain.localeCompare(b.domain)
    const av = a.scores[sortKey] ?? -1
    const bv = b.scores[sortKey] ?? -1
    return bv - av
  })

  const sortKeys: SortKey[] = ['domain', 'performance', 'seo', 'ai_readiness', 'ui_ux', 'policy']

  return (
    <div>
      <PageHeader title="Overview" action={<RunAuditButton />} />
      <div className="mb-4 flex flex-wrap gap-2">
        {sortKeys.map((key) => (
          <button
            key={key}
            onClick={() => setSortKey(key)}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              sortKey === key
                ? 'border-indigo-600 bg-indigo-600 text-white'
                : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-50'
            }`}
          >
            {key}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {sorted.map((site) => (
          <Link to={`/sites/${encodeURIComponent(site.domain)}`} key={site.domain} className="block">
            <Card className="transition hover:border-indigo-300 hover:shadow-md">
              <h2 className="text-base font-semibold text-slate-900">{site.display_name}</h2>
              <p className="mb-3 text-sm text-slate-500">{site.domain}</p>
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Performance</span><Badge value={site.scores.performance} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">SEO</span><Badge value={site.scores.seo} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">AI Readiness</span><Badge value={site.scores.ai_readiness} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">UI/UX</span><Badge value={site.scores.ui_ux} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Policy</span><Badge value={site.scores.policy} /></div>
              </div>
              {site.run_timestamp ? (
                <p className="mt-3 text-xs text-slate-400">Last run: {site.run_timestamp}</p>
              ) : (
                <p className="mt-3 text-xs italic text-slate-400">No runs yet</p>
              )}
            </Card>
          </Link>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Replace the full contents of `web/frontend/src/components/RunAuditButton.tsx`**

```tsx
import { useEffect, useRef, useState } from 'react'
import { startRun, streamRun } from '../api'
import Button from './Button'

export default function RunAuditButton() {
  const [status, setStatus] = useState<'idle' | 'running' | 'done' | 'error' | 'disconnected'>('idle')
  const [logLines, setLogLines] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const cleanupRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    return () => {
      cleanupRef.current?.()
    }
  }, [])

  async function handleClick() {
    setError(null)
    setLogLines([])
    setStatus('running')
    try {
      const { run_id } = await startRun()
      cleanupRef.current = streamRun(
        run_id,
        (line) => setLogLines((prev) => [...prev, line]),
        (exitCode) => setStatus(exitCode === 0 ? 'done' : 'error'),
        () => setStatus('disconnected'),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setStatus('error')
    }
  }

  return (
    <div>
      <Button onClick={handleClick} disabled={status === 'running'}>
        {status === 'running' ? 'Running…' : 'Run Audit'}
      </Button>
      {error && <p className="mt-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
      {logLines.length > 0 && (
        <pre className="mt-2 max-h-52 overflow-y-auto rounded-lg bg-slate-900 p-3 text-xs text-emerald-300">
          {logLines.join('\n')}
        </pre>
      )}
      {status === 'done' && <p className="mt-2 rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-700">Run complete.</p>}
      {status === 'error' && !error && (
        <p className="mt-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">Run failed — check the log above.</p>
      )}
      {status === 'disconnected' && (
        <p className="mt-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          Log stream disconnected — the run may still be in progress in the background; reload
          the page to check its status.
        </p>
      )}
    </div>
  )
}
```

- [ ] **Step 3: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 4: Commit**

```bash
git add web/frontend/src/pages/Overview.tsx web/frontend/src/components/RunAuditButton.tsx
git commit -m "Migrate Overview page and RunAuditButton to Tailwind"
```

---

### Task 5: Migrate SiteDetail.tsx + TrendChart.tsx

**Files:**
- Modify: `web/frontend/src/pages/SiteDetail.tsx`
- Modify: `web/frontend/src/components/TrendChart.tsx`

**Interfaces:**
- Consumes: `Badge`, `Card` (Task 2).

- [ ] **Step 1: In `web/frontend/src/components/TrendChart.tsx`, change only the empty-state line**

Change:
```tsx
    return <p className="empty-state">Not enough history yet for a trend chart.</p>
```
to:
```tsx
    return <p className="text-sm italic text-slate-400">Not enough history yet for a trend chart.</p>
```
Nothing else in this file changes — the chart rendering logic is untouched.

- [ ] **Step 2: Replace the full contents of `web/frontend/src/pages/SiteDetail.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getSiteDetail, SiteDetail as SiteDetailType } from '../api'
import Badge from '../components/Badge'
import TrendChart from '../components/TrendChart'
import Card from '../components/Card'

export default function SiteDetail() {
  const { domain } = useParams<{ domain: string }>()
  const [detail, setDetail] = useState<SiteDetailType | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!domain) return
    setDetail(null)
    setError(null)
    getSiteDetail(domain).then(setDetail).catch((e) => setError(e.message))
  }, [domain])

  if (error) return <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
  if (detail === null) return <p className="text-sm text-slate-500">Loading…</p>

  const report = detail.report

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{domain}</h1>
        <p className="text-sm text-slate-400">Last run: {detail.run_timestamp}</p>
      </div>

      <Card>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Performance</span><Badge value={report.performance} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">SEO</span><Badge value={report.seo} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">AI Readiness</span><Badge value={report.ai_readiness} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">UI/UX</span><Badge value={report.ui_ux} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Policy</span><Badge value={report.policy} /></div>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Score Trend</h2>
        <TrendChart history={detail.history} />
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">SEO</h2>
        <div className="space-y-1 text-sm text-slate-700">
          <p>Title: {report.seo_data?.title || <em className="text-slate-400">missing</em>}</p>
          <p>Meta description: {report.seo_data?.meta_description || <em className="text-slate-400">missing</em>}</p>
          <p>Canonical: {report.seo_data?.canonical || <em className="text-slate-400">missing</em>}</p>
          <p>Word count: {report.seo_data?.word_count}</p>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Broken Links ({report.broken_links?.length ?? 0})</h2>
        {report.broken_links?.length ? (
          <ul className="list-inside list-disc space-y-1 text-sm text-slate-700">
            {report.broken_links.map((link: any) => (
              <li key={link.url}>{link.url} — {link.status ?? link.error}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm italic text-slate-400">No broken links found.</p>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">AI Crawler Readiness</h2>
        <p className="mb-3 text-sm text-slate-700">JS shell: {report.ai_result?.js_shell?.is_js_shell ? 'Yes ⚠️' : 'No'}</p>
        <div className="overflow-hidden rounded-lg border border-slate-200">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
              <tr><th className="px-3 py-2 text-left">Crawler</th><th className="px-3 py-2 text-left">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {Object.entries(report.ai_result?.robots ?? {}).map(([agent, status]) => (
                <tr key={agent} className="hover:bg-slate-50">
                  <td className="px-3 py-2">{agent}</td>
                  <td className="px-3 py-2">{status as string}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Policy</h2>
        {report.policy_matches?.length ? (
          <ul className="list-inside list-disc space-y-1 text-sm text-slate-700">
            {report.policy_matches.map((m: any, i: number) => (
              <li key={i}>"{m.term}": {m.context}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm italic text-slate-400">No banned terms found.</p>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Core Web Vitals</h2>
        {report.perf_result ? (
          <pre className="overflow-x-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-700">{JSON.stringify(report.perf_result, null, 2)}</pre>
        ) : (
          <p className="text-sm italic text-slate-400">Not configured (no PAGESPEED_API_KEY).</p>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Search Console</h2>
        {report.gsc_result ? (
          <div className="space-y-1 text-sm text-slate-700">
            <p>Clicks (90d): {report.gsc_result.clicks}</p>
            <p>Impressions (90d): {report.gsc_result.impressions}</p>
          </div>
        ) : (
          <p className="text-sm italic text-slate-400">Not configured (no credentials.json).</p>
        )}
      </Card>
    </div>
  )
}
```

- [ ] **Step 3: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 4: Commit**

```bash
git add web/frontend/src/pages/SiteDetail.tsx web/frontend/src/components/TrendChart.tsx
git commit -m "Migrate SiteDetail page and TrendChart empty-state to Tailwind"
```

---

### Task 6: Migrate SiteAudit.tsx

**Files:**
- Modify: `web/frontend/src/pages/SiteAudit.tsx`

**Interfaces:**
- Consumes: `PageHeader` (Task 2).

- [ ] **Step 1: Replace the full contents of `web/frontend/src/pages/SiteAudit.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { listIssues, Issue } from '../api'
import PageHeader from '../components/PageHeader'

export default function SiteAudit() {
  const [issues, setIssues] = useState<Issue[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [filterDomain, setFilterDomain] = useState('')
  const [filterType, setFilterType] = useState('')

  useEffect(() => {
    listIssues().then(setIssues).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
  if (issues === null) return <p className="text-sm text-slate-500">Loading…</p>

  const filtered = issues.filter(
    (i) => (!filterDomain || i.domain === filterDomain) && (!filterType || i.type === filterType),
  )
  const domains = [...new Set(issues.map((i) => i.domain))]
  const types = [...new Set(issues.map((i) => i.type))]

  const selectClass = 'rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700'

  return (
    <div>
      <PageHeader title="Site Audit" />
      <div className="mb-4 flex gap-3">
        <select className={selectClass} value={filterDomain} onChange={(e) => setFilterDomain(e.target.value)}>
          <option value="">All domains</option>
          {domains.map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
        <select className={selectClass} value={filterType} onChange={(e) => setFilterType(e.target.value)}>
          <option value="">All types</option>
          {types.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
      </div>
      {filtered.length === 0 ? (
        <p className="text-sm italic text-slate-400">No issues found.</p>
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
              <tr><th className="px-3 py-2 text-left">Domain</th><th className="px-3 py-2 text-left">Type</th><th className="px-3 py-2 text-left">Severity</th><th className="px-3 py-2 text-left">Detail</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {filtered.map((issue, i) => {
                const borderClass =
                  issue.severity === 'critical' ? 'border-l-4 border-red-600' :
                  issue.severity === 'important' ? 'border-l-4 border-amber-600' : ''
                return (
                  <tr key={i} className="hover:bg-slate-50">
                    <td className={`px-3 py-2 ${borderClass}`}>{issue.domain}</td>
                    <td className="px-3 py-2">{issue.type}</td>
                    <td className="px-3 py-2">{issue.severity}</td>
                    <td className="px-3 py-2">{issue.detail}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
```

Note: the severity left-border indicator (previously `.severity-critical`/`.severity-important`
CSS rules targeting `td:first-child`) is now computed inline per-row as `borderClass`,
applied to the first `<td>` — same visual behavior, no CSS class dependency.

- [ ] **Step 2: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/pages/SiteAudit.tsx
git commit -m "Migrate SiteAudit page to Tailwind"
```

---

### Task 7: Migrate Trends.tsx

**Files:**
- Modify: `web/frontend/src/pages/Trends.tsx`

**Interfaces:**
- Consumes: `Card`, `PageHeader` (Task 2).

- [ ] **Step 1: Replace the full contents of `web/frontend/src/pages/Trends.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { listSites, getSiteDetail, SiteSummary, SiteDetail } from '../api'
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'
import Card from '../components/Card'
import PageHeader from '../components/PageHeader'

const COLORS = ['#2563eb', '#16a34a', '#d97706', '#dc2626', '#7c3aed', '#0891b2', '#ca8a04', '#db2777', '#059669']

export default function Trends() {
  const [sites, setSites] = useState<SiteSummary[] | null>(null)
  const [details, setDetails] = useState<Record<string, SiteDetail>>({})
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listSites()
      .then(async (list) => {
        setSites(list)
        const entries = await Promise.all(
          list
            .filter((s) => s.run_timestamp)
            .map(async (s) => [s.domain, await getSiteDetail(s.domain)] as const),
        )
        setDetails(Object.fromEntries(entries))
      })
      .catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
  if (sites === null) return <p className="text-sm text-slate-500">Loading…</p>

  const withHistory = sites.filter((s) => details[s.domain]?.history?.length > 1)

  if (withHistory.length === 0) {
    return <p className="text-sm italic text-slate-400">Not enough run history yet across any site for trend charts.</p>
  }

  const timestamps = [...new Set(withHistory.flatMap((s) => details[s.domain].history.map((h) => h.run_timestamp)))].sort()
  const merged = timestamps.map((ts) => {
    const row: Record<string, string | number | null> = { run_timestamp: ts }
    withHistory.forEach((s) => {
      const point = details[s.domain].history.find((h) => h.run_timestamp === ts)
      row[s.domain] = point ? point.seo_score : null
    })
    return row
  })

  return (
    <div>
      <PageHeader title="Trends" />
      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">SEO Score Across Sites</h2>
        <ResponsiveContainer width="100%" height={400}>
          <LineChart data={merged}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="run_timestamp" tick={{ fontSize: 11 }} />
            <YAxis domain={[0, 100]} />
            <Tooltip />
            <Legend />
            {withHistory.map((s, i) => (
              <Line key={s.domain} type="monotone" dataKey={s.domain} stroke={COLORS[i % COLORS.length]} connectNulls />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </Card>
    </div>
  )
}
```

- [ ] **Step 2: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/pages/Trends.tsx
git commit -m "Migrate Trends page to Tailwind"
```

---

### Task 8: Migrate Schedule.tsx

**Files:**
- Modify: `web/frontend/src/pages/Schedule.tsx`

**Interfaces:**
- Consumes: `PageHeader` (Task 2).

- [ ] **Step 1: Replace the full contents of `web/frontend/src/pages/Schedule.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { listSchedules, updateSchedule, Schedule } from '../api'
import PageHeader from '../components/PageHeader'

const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export default function SchedulePage() {
  const [schedules, setSchedules] = useState<Schedule[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [savingDomain, setSavingDomain] = useState<string | null>(null)

  useEffect(() => {
    listSchedules().then(setSchedules).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
  if (schedules === null) return <p className="text-sm text-slate-500">Loading…</p>

  async function handleChange(domain: string, patch: Partial<Schedule>) {
    const current = schedules!.find((s) => s.domain === domain)!
    const updated = { ...current, ...patch }
    setSchedules(schedules!.map((s) => (s.domain === domain ? updated : s)))
    setSavingDomain(domain)
    try {
      await updateSchedule(domain, {
        enabled: updated.enabled,
        frequency: updated.frequency,
        time_of_day: updated.time_of_day,
        day_of_week: updated.frequency === 'weekly' ? (updated.day_of_week ?? 0) : null,
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSavingDomain(null)
    }
  }

  const inputClass = 'rounded-md border border-slate-300 px-2 py-1 text-sm text-slate-700'

  return (
    <div>
      <PageHeader title="Schedule" />
      <p className="mb-6 -mt-3 text-sm italic text-slate-400">
        Runs only while this server is running — no external cron needed, but a closed app
        or sleeping machine means a scheduled run is simply skipped, not caught up.
      </p>
      <div className="overflow-hidden rounded-lg border border-slate-200">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
            <tr>
              <th className="px-3 py-2 text-left">Site</th>
              <th className="px-3 py-2 text-left">Enabled</th>
              <th className="px-3 py-2 text-left">Frequency</th>
              <th className="px-3 py-2 text-left">Time</th>
              <th className="px-3 py-2 text-left">Day</th>
              <th className="px-3 py-2 text-left">Last scheduled run</th>
              <th className="px-3 py-2 text-left">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {schedules.map((s) => (
              <tr key={s.domain} className="hover:bg-slate-50">
                <td className="px-3 py-2 font-medium text-slate-900">{s.display_name}</td>
                <td className="px-3 py-2">
                  <input
                    type="checkbox"
                    checked={s.enabled}
                    onChange={(e) => handleChange(s.domain, { enabled: e.target.checked })}
                    className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                  />
                </td>
                <td className="px-3 py-2">
                  <select
                    className={inputClass}
                    value={s.frequency}
                    onChange={(e) => handleChange(s.domain, { frequency: e.target.value as 'daily' | 'weekly' })}
                  >
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                  </select>
                </td>
                <td className="px-3 py-2">
                  <input
                    type="time"
                    className={inputClass}
                    value={s.time_of_day}
                    onChange={(e) => handleChange(s.domain, { time_of_day: e.target.value })}
                  />
                </td>
                <td className="px-3 py-2">
                  {s.frequency === 'weekly' ? (
                    <select
                      className={inputClass}
                      value={s.day_of_week ?? 0}
                      onChange={(e) => handleChange(s.domain, { day_of_week: Number(e.target.value) })}
                    >
                      {DAY_NAMES.map((name, i) => (
                        <option key={i} value={i}>{name}</option>
                      ))}
                    </select>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>
                <td className="px-3 py-2 text-slate-600">{s.last_scheduled_run_at ?? <span className="italic text-slate-400">Never</span>}</td>
                <td className="px-3 py-2 text-xs text-slate-500">{savingDomain === s.domain ? 'Saving…' : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/pages/Schedule.tsx
git commit -m "Migrate Schedule page to Tailwind"
```

---

### Task 9: Migrate Competitive.tsx

**Files:**
- Modify: `web/frontend/src/pages/Competitive.tsx`

**Interfaces:**
- Consumes: `Button`, `Card`, `PageHeader` (Task 2).

**Note on scope:** this task bundles one intentional, tiny non-visual fix alongside the
restyle: the rank-tracking and keyword-gap table visibility checks change from
`snapshot?.rank_tracking ?` to `snapshot?.rank_tracking?.length ?` (and the same for
`keyword_gap`). The old check treated an empty array (`[]`, returned when a site has zero
configured keywords/competitors — the actual state of every currently-configured site) as
"has data," rendering an empty header-only table instead of the "No data yet." message.
This is a one-character truthiness fix, bundled here because this task already fully
rewrites every line that touches it — not a new behavior, a correction of what the existing
check already intended.

- [ ] **Step 1: Replace the full contents of `web/frontend/src/pages/Competitive.tsx`**

```tsx
import { useEffect, useState } from 'react'
import {
  FlowBSnapshot,
  getFlowBEstimate,
  getFlowBHistory,
  getFlowBStatus,
  listSites,
  runFlowB,
  SiteSummary,
} from '../api'
import Button from '../components/Button'
import Card from '../components/Card'
import PageHeader from '../components/PageHeader'

export default function CompetitivePage() {
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [sites, setSites] = useState<SiteSummary[]>([])
  const [snapshots, setSnapshots] = useState<Record<string, FlowBSnapshot>>({})
  const [runningDomain, setRunningDomain] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getFlowBStatus().then((s) => setEnabled(s.enabled)).catch(() => setEnabled(false))
  }, [])

  useEffect(() => {
    if (!enabled) return
    listSites().then((list) => {
      setSites(list)
      list.forEach((site) => {
        getFlowBHistory(site.domain)
          .then((snapshot) => setSnapshots((prev) => ({ ...prev, [site.domain]: snapshot })))
          .catch(() => {})
      })
    })
  }, [enabled])

  if (enabled === null) return <p className="text-sm text-slate-500">Loading…</p>

  if (!enabled) {
    return (
      <div>
        <PageHeader title="Competitive Data" />
        <p className="-mt-3 text-sm italic text-slate-400">
          Flow B is not configured. Set DATAFORSEO_ENABLED=true and DATAFORSEO_LOGIN /
          DATAFORSEO_PASSWORD in the backend environment, then reload this page.
        </p>
      </div>
    )
  }

  async function handleRun(domain: string) {
    setError(null)
    try {
      const estimate = await getFlowBEstimate(domain)
      const confirmed = window.confirm(
        `Run competitive data check for ${domain}?\n` +
        `Estimated cost: $${estimate.estimated_cost_usd.toFixed(2)} ` +
        `(${estimate.keyword_count} keywords, ${estimate.competitor_count} competitors). ` +
        `This calls the paid DataForSEO API.`
      )
      if (!confirmed) return

      setRunningDomain(domain)
      const snapshot = await runFlowB(domain)
      setSnapshots((prev) => ({ ...prev, [domain]: snapshot }))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setRunningDomain(null)
    }
  }

  return (
    <div>
      <PageHeader title="Competitive Data" />
      {error && <p className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
      <div className="space-y-6">
        {sites.map((site) => {
          const snapshot = snapshots[site.domain]
          return (
            <Card key={site.domain}>
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-lg font-semibold text-slate-900">{site.display_name}</h2>
                <Button onClick={() => handleRun(site.domain)} disabled={runningDomain === site.domain}>
                  {runningDomain === site.domain ? 'Running…' : 'Run Competitive Data'}
                </Button>
              </div>

              <h3 className="mb-2 text-sm font-semibold text-slate-700">Rank tracking</h3>
              {snapshot?.rank_tracking?.length ? (
                <div className="mb-4 overflow-hidden rounded-lg border border-slate-200">
                  <table className="w-full text-sm">
                    <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
                      <tr><th className="px-3 py-2 text-left">Keyword</th><th className="px-3 py-2 text-left">Position</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {snapshot.rank_tracking.map((r) => (
                        <tr key={r.keyword} className="hover:bg-slate-50">
                          <td className="px-3 py-2">{r.keyword}</td>
                          <td className="px-3 py-2">{r.position ?? 'Not found'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="mb-4 text-sm italic text-slate-400">No data yet.</p>}

              <h3 className="mb-2 text-sm font-semibold text-slate-700">Keyword gap</h3>
              {snapshot?.keyword_gap?.length ? (
                <div className="mb-4 overflow-hidden rounded-lg border border-slate-200">
                  <table className="w-full text-sm">
                    <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
                      <tr><th className="px-3 py-2 text-left">Competitor</th><th className="px-3 py-2 text-left">Keyword</th><th className="px-3 py-2 text-left">Their position</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {snapshot.keyword_gap.map((g, i) => (
                        <tr key={i} className="hover:bg-slate-50">
                          <td className="px-3 py-2">{g.competitor_domain}</td>
                          <td className="px-3 py-2">{g.keyword}</td>
                          <td className="px-3 py-2">{g.competitor_position}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="mb-4 text-sm italic text-slate-400">No data yet.</p>}

              <h3 className="mb-2 text-sm font-semibold text-slate-700">Backlinks</h3>
              {snapshot?.backlinks ? (
                <p className="text-sm text-slate-700">
                  {snapshot.backlinks.referring_domains ?? '—'} referring domains,{' '}
                  {snapshot.backlinks.total_backlinks ?? '—'} total backlinks
                </p>
              ) : <p className="text-sm italic text-slate-400">No data yet.</p>}
            </Card>
          )
        })}
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/pages/Competitive.tsx
git commit -m "Migrate Competitive page to Tailwind, fix empty-array truthiness check"
```

---

### Task 10: Cleanup verification + live visual smoke test

No source changes expected — this task verifies the migration is complete and the running
app looks and behaves correctly. If it finds a leftover reference to a deleted CSS class or
any visual/functional regression, fix it, note the fix clearly, and commit.

- [ ] **Step 1: Confirm no stray references to deleted CSS classes remain**

```bash
cd /path/to/repo/root
grep -rn "className=\"[^\"]*\(badge\|scorecard\|page-header\|score-rows\|empty-state\|error-banner\|success-banner\|run-audit\|run-log\|sort-controls\|filters\|severity-\)" web/frontend/src/
```

Expected: no matches (every old custom-class reference should have been replaced by
Tailwind utilities across Tasks 1-9). If any match is found, replace it with the equivalent
Tailwind utility string from this plan's Global Constraints section, and note the fix.

- [ ] **Step 2: Confirm `index.css` contains only the Tailwind import**

```bash
cat web/frontend/src/index.css
```

Expected: exactly `@import "tailwindcss";` (one line, nothing else).

- [ ] **Step 3: Full build**

```bash
cd web/frontend
npm run build
```

Expected: succeeds, no TypeScript errors.

- [ ] **Step 4: Start the backend and open every page**

```bash
cd /path/to/repo/root
source venv/bin/activate
uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 &
sleep 2
curl -s -o /dev/null -w "/ -> %{http_code}\n" http://127.0.0.1:8000/
```

Then, using a browser tool (or manual visual inspection), open
`http://127.0.0.1:8000/` and check each of: Overview, a site's detail page (click a
scorecard), Site Audit, Trends, Schedule, and (if Flow B happens to be enabled in this
environment) Competitive. For each page, confirm:
- No browser console errors.
- The indigo/slate color system, card styling, and table styling described in the design
  spec (`docs/superpowers/specs/2026-08-10-ui-overhaul-design.md`) are visibly applied —
  not the old flat/unstyled look.
- All existing interactions still work: sort buttons on Overview, clicking into a site's
  detail page, the Site Audit domain/type filters, the Schedule page's toggle/frequency/
  time inputs (try changing one and confirming it saves), the "Run Audit" button's
  click-through (starting a run and seeing it stream is enough to confirm — no need to
  wait for full completion).

- [ ] **Step 5: Stop the server**

```bash
lsof -ti:8000 -sTCP:LISTEN | xargs -r kill
```

- [ ] **Step 6: If everything passed, there's nothing further to commit**

This task is verification-only unless Step 1 or Step 4 found something to fix, in which
case commit that fix with a clear message describing what was wrong and where.
