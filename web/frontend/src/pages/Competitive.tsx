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

  if (enabled === null) return <p>Loading…</p>

  if (!enabled) {
    return (
      <div>
        <h1>Competitive Data</h1>
        <p className="empty-state">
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
      <h1>Competitive Data</h1>
      {error && <p className="error-banner">{error}</p>}
      {sites.map((site) => {
        const snapshot = snapshots[site.domain]
        return (
          <div key={site.domain} className="competitive-site-block">
            <h2>{site.display_name}</h2>
            <button onClick={() => handleRun(site.domain)} disabled={runningDomain === site.domain}>
              {runningDomain === site.domain ? 'Running…' : 'Run Competitive Data'}
            </button>

            <h3>Rank tracking</h3>
            {snapshot?.rank_tracking ? (
              <table>
                <thead><tr><th>Keyword</th><th>Position</th></tr></thead>
                <tbody>
                  {snapshot.rank_tracking.map((r) => (
                    <tr key={r.keyword}><td>{r.keyword}</td><td>{r.position ?? 'Not found'}</td></tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="empty-state">No data yet.</p>}

            <h3>Keyword gap</h3>
            {snapshot?.keyword_gap ? (
              <table>
                <thead><tr><th>Competitor</th><th>Keyword</th><th>Their position</th></tr></thead>
                <tbody>
                  {snapshot.keyword_gap.map((g, i) => (
                    <tr key={i}><td>{g.competitor_domain}</td><td>{g.keyword}</td><td>{g.competitor_position}</td></tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="empty-state">No data yet.</p>}

            <h3>Backlinks</h3>
            {snapshot?.backlinks ? (
              <p>
                {snapshot.backlinks.referring_domains ?? '—'} referring domains,{' '}
                {snapshot.backlinks.total_backlinks ?? '—'} total backlinks
              </p>
            ) : <p className="empty-state">No data yet.</p>}
          </div>
        )
      })}
    </div>
  )
}
