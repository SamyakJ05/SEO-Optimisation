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
  const [sortKey, setSortKey] = useState<SortKey>('overall')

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

  const sortKeys: SortKey[] = ['overall', 'domain', 'performance', 'seo', 'ai_readiness', 'ui_ux', 'policy', 'schema']

  return (
    <div className="overview-page">
      <PageHeader title="Overview" action={<RunAuditButton />} />
      <section className="overview-intro">
        <div><p className="app-eyebrow">Your site portfolio</p><h2>See what deserves <em>attention next.</em></h2><p>Every score is an invitation to investigate. Start with the signals that will make the biggest difference.</p></div>
        <div className="overview-orb"><span>◌</span><small>Live audit<br />intelligence</small></div>
      </section>
      <div className="sort-bar">
        <span>Sort by</span>
        <div className="flex flex-wrap gap-2">
        {sortKeys.map((key) => (
          <button
            key={key}
            onClick={() => setSortKey(key)}
            className={`sort-pill rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              sortKey === key
                ? 'border-indigo-600 bg-indigo-600 text-white'
                : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-50'
            }`}
          >
            {key}
          </button>
        ))}
        </div>
      </div>
      <div className="site-grid">
        {sorted.map((site) => (
          <Link to={`/app/sites/${encodeURIComponent(site.domain)}`} key={site.domain} className="block">
            <Card className="site-card transition hover:border-indigo-300 hover:shadow-md">
              <div className="site-card-top"><span className="site-mark">{site.display_name.slice(0, 1).toUpperCase()}</span><span className="site-card-arrow">↗</span></div>
              <h2 className="text-base font-semibold text-slate-900">{site.display_name}</h2>
              <p className="mb-3 text-sm text-slate-500">{site.domain}</p>
              <div className="site-overall mb-3 border-b border-slate-100 pb-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-slate-700">Overall</span>
                  <Badge value={site.scores.overall} size="lg" />
                </div>
                <p className="mt-1 text-xs text-slate-400">Not a ranking signal — a prioritization aid.</p>
              </div>
              <div className="score-list space-y-1.5">
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Performance</span><Badge value={site.scores.performance} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">SEO</span><Badge value={site.scores.seo} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">AI Readiness</span><Badge value={site.scores.ai_readiness} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">UI/UX</span><Badge value={site.scores.ui_ux} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Policy</span><Badge value={site.scores.policy} /></div>
                <div className="flex items-center justify-between text-sm"><span className="text-slate-600">Schema</span><Badge value={site.scores.schema} /></div>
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
      {sorted.length === 0 && <Card className="empty-state"><span>◌</span><h2>No sites yet</h2><p>Add a site to <code>config/sites.yaml</code>, then run your first audit.</p></Card>}
    </div>
  )
}
