import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getSiteDetail, SiteDetail as SiteDetailType } from '../api'
import ScoreBadge from '../components/ScoreBadge'
import TrendChart from '../components/TrendChart'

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

  if (error) return <p className="error-banner">{error}</p>
  if (detail === null) return <p>Loading…</p>

  const report = detail.report

  return (
    <div>
      <h1>{domain}</h1>
      <p className="run-timestamp">Last run: {detail.run_timestamp}</p>

      <div className="score-rows">
        <div><span>Performance</span><ScoreBadge value={report.performance} /></div>
        <div><span>SEO</span><ScoreBadge value={report.seo} /></div>
        <div><span>AI Readiness</span><ScoreBadge value={report.ai_readiness} /></div>
        <div><span>UI/UX</span><ScoreBadge value={report.ui_ux} /></div>
        <div><span>Policy</span><ScoreBadge value={report.policy} /></div>
      </div>

      <h2>Score Trend</h2>
      <TrendChart history={detail.history} />

      <h2>SEO</h2>
      <p>Title: {report.seo_data?.title || <em>missing</em>}</p>
      <p>Meta description: {report.seo_data?.meta_description || <em>missing</em>}</p>
      <p>Canonical: {report.seo_data?.canonical || <em>missing</em>}</p>
      <p>Word count: {report.seo_data?.word_count}</p>

      <h2>Broken Links ({report.broken_links?.length ?? 0})</h2>
      {report.broken_links?.length ? (
        <ul>
          {report.broken_links.map((link: any) => (
            <li key={link.url}>{link.url} — {link.status ?? link.error}</li>
          ))}
        </ul>
      ) : (
        <p className="empty-state">No broken links found.</p>
      )}

      <h2>AI Crawler Readiness</h2>
      <p>JS shell: {report.ai_result?.js_shell?.is_js_shell ? 'Yes ⚠️' : 'No'}</p>
      <table>
        <thead><tr><th>Crawler</th><th>Status</th></tr></thead>
        <tbody>
          {Object.entries(report.ai_result?.robots ?? {}).map(([agent, status]) => (
            <tr key={agent}><td>{agent}</td><td>{status as string}</td></tr>
          ))}
        </tbody>
      </table>

      <h2>Policy</h2>
      {report.policy_matches?.length ? (
        <ul>
          {report.policy_matches.map((m: any, i: number) => (
            <li key={i}>"{m.term}": {m.context}</li>
          ))}
        </ul>
      ) : (
        <p className="empty-state">No banned terms found.</p>
      )}

      <h2>Core Web Vitals</h2>
      {report.perf_result ? (
        <pre>{JSON.stringify(report.perf_result, null, 2)}</pre>
      ) : (
        <p className="empty-state">Not configured (no PAGESPEED_API_KEY).</p>
      )}

      <h2>Search Console</h2>
      {report.gsc_result ? (
        <div>
          <p>Clicks (90d): {report.gsc_result.clicks}</p>
          <p>Impressions (90d): {report.gsc_result.impressions}</p>
        </div>
      ) : (
        <p className="empty-state">Not configured (no credentials.json).</p>
      )}
    </div>
  )
}
