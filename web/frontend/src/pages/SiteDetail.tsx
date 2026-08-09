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
