import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getSiteDetail, SiteDetail as SiteDetailType } from '../api'
import ReportSections from '../components/ReportSections'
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

      <ReportSections report={report} />

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Score Trend</h2>
        <TrendChart history={detail.history} />
      </Card>
    </div>
  )
}
