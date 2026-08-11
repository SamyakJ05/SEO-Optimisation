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
        `(${estimate.keyword_count} keywords, ${estimate.competitor_count} competitors, plus keyword ideas). ` +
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

              <h3 className="mb-2 text-sm font-semibold text-slate-700">Keyword ideas</h3>
              {snapshot?.keyword_ideas?.length ? (
                <div className="mb-4 overflow-hidden rounded-lg border border-slate-200">
                  <table className="w-full text-sm">
                    <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
                      <tr><th className="px-3 py-2 text-left">Keyword</th><th className="px-3 py-2 text-left">Search volume</th><th className="px-3 py-2 text-left">Competition</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {snapshot.keyword_ideas.map((idea, i) => (
                        <tr key={i} className="hover:bg-slate-50">
                          <td className="px-3 py-2">{idea.keyword}</td>
                          <td className="px-3 py-2">{idea.search_volume ?? '—'}</td>
                          <td className="px-3 py-2">{idea.competition_level ?? '—'}</td>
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
