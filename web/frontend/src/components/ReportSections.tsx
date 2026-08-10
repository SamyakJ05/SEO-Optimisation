import Badge from './Badge'
import Card from './Card'

interface Props {
  report: Record<string, any>
}

export default function ReportSections({ report }: Props) {
  return (
    <>
      <Card>
        <div className="mb-4 border-b border-slate-100 pb-4">
          <div className="flex items-center justify-between">
            <span className="text-base font-semibold text-slate-700">Overall Health Score</span>
            <Badge value={report.overall} size="lg" />
          </div>
          <p className="mt-2 text-xs text-slate-500">A prioritization aid, not a Google ranking signal — the individual findings below matter more.</p>
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Performance</span><Badge value={report.performance} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">SEO</span><Badge value={report.seo} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">AI Readiness</span><Badge value={report.ai_readiness} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">UI/UX</span><Badge value={report.ui_ux} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Policy</span><Badge value={report.policy} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Schema</span><Badge value={report.schema} /></div>
        </div>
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
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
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
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Structured Data</h2>
        {report.schema_result?.entities?.length ? (
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-3 py-2 text-left">Type</th>
                  <th className="px-3 py-2 text-left">Missing required</th>
                  <th className="px-3 py-2 text-left">Missing recommended</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {report.schema_result.entities.map((entity: any, i: number) => (
                  <tr key={i} className="hover:bg-slate-50">
                    <td className="px-3 py-2">
                      {Array.isArray(entity.type) ? entity.type.join(', ') : (entity.type ?? 'Unrecognized')}
                      {!entity.recognized && <span className="ml-2 text-xs italic text-slate-400">(unrecognized type)</span>}
                    </td>
                    <td className="px-3 py-2 text-red-700">{entity.missing_required?.join(', ') || '—'}</td>
                    <td className="px-3 py-2 text-amber-700">{entity.missing_recommended?.join(', ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm italic text-slate-400">No structured data (JSON-LD) found on this site.</p>
        )}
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
    </>
  )
}
