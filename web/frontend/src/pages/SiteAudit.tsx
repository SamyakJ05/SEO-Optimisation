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
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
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
