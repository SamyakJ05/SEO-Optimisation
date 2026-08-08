import { useEffect, useState } from 'react'
import { listIssues, Issue } from '../api'

export default function SiteAudit() {
  const [issues, setIssues] = useState<Issue[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [filterDomain, setFilterDomain] = useState('')
  const [filterType, setFilterType] = useState('')

  useEffect(() => {
    listIssues().then(setIssues).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error-banner">{error}</p>
  if (issues === null) return <p>Loading…</p>

  const filtered = issues.filter(
    (i) => (!filterDomain || i.domain === filterDomain) && (!filterType || i.type === filterType),
  )
  const domains = [...new Set(issues.map((i) => i.domain))]
  const types = [...new Set(issues.map((i) => i.type))]

  return (
    <div>
      <h1>Site Audit</h1>
      <div className="filters">
        <select value={filterDomain} onChange={(e) => setFilterDomain(e.target.value)}>
          <option value="">All domains</option>
          {domains.map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
        <select value={filterType} onChange={(e) => setFilterType(e.target.value)}>
          <option value="">All types</option>
          {types.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
      </div>
      {filtered.length === 0 ? (
        <p className="empty-state">No issues found.</p>
      ) : (
        <table>
          <thead><tr><th>Domain</th><th>Type</th><th>Severity</th><th>Detail</th></tr></thead>
          <tbody>
            {filtered.map((issue, i) => (
              <tr key={i} className={`severity-${issue.severity}`}>
                <td>{issue.domain}</td>
                <td>{issue.type}</td>
                <td>{issue.severity}</td>
                <td>{issue.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
