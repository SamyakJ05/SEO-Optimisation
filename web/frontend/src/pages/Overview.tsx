import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { listSites, SiteSummary } from '../api'
import ScoreBadge from '../components/ScoreBadge'
import RunAuditButton from '../components/RunAuditButton'

type SortKey = keyof SiteSummary['scores'] | 'domain'

export default function Overview() {
  const [sites, setSites] = useState<SiteSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sortKey, setSortKey] = useState<SortKey>('domain')

  useEffect(() => {
    listSites().then(setSites).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error-banner">Failed to load sites: {error}</p>
  if (sites === null) return <p>Loading…</p>

  const sorted = [...sites].sort((a, b) => {
    if (sortKey === 'domain') return a.domain.localeCompare(b.domain)
    const av = a.scores[sortKey] ?? -1
    const bv = b.scores[sortKey] ?? -1
    return bv - av
  })

  return (
    <div>
      <div className="page-header">
        <h1>Overview</h1>
        <RunAuditButton />
      </div>
      <div className="sort-controls">
        Sort by:{' '}
        {(['domain', 'performance', 'seo', 'ai_readiness', 'ui_ux', 'policy'] as SortKey[]).map((key) => (
          <button key={key} onClick={() => setSortKey(key)} className={sortKey === key ? 'active' : ''}>
            {key}
          </button>
        ))}
      </div>
      <div className="scorecard-grid">
        {sorted.map((site) => (
          <Link to={`/sites/${encodeURIComponent(site.domain)}`} key={site.domain} className="scorecard">
            <h2>{site.display_name}</h2>
            <p className="domain">{site.domain}</p>
            <div className="score-rows">
              <div><span>Performance</span><ScoreBadge value={site.scores.performance} /></div>
              <div><span>SEO</span><ScoreBadge value={site.scores.seo} /></div>
              <div><span>AI Readiness</span><ScoreBadge value={site.scores.ai_readiness} /></div>
              <div><span>UI/UX</span><ScoreBadge value={site.scores.ui_ux} /></div>
              <div><span>Policy</span><ScoreBadge value={site.scores.policy} /></div>
            </div>
            {site.run_timestamp ? (
              <p className="run-timestamp">Last run: {site.run_timestamp}</p>
            ) : (
              <p className="empty-state">No runs yet</p>
            )}
          </Link>
        ))}
      </div>
    </div>
  )
}
