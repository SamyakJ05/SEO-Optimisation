import { useEffect, useState } from 'react'
import { listSites, getSiteDetail, SiteSummary, SiteDetail } from '../api'
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'
import Card from '../components/Card'
import PageHeader from '../components/PageHeader'

const COLORS = ['#2563eb', '#16a34a', '#d97706', '#dc2626', '#7c3aed', '#0891b2', '#ca8a04', '#db2777', '#059669']

export default function Trends() {
  const [sites, setSites] = useState<SiteSummary[] | null>(null)
  const [details, setDetails] = useState<Record<string, SiteDetail>>({})
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listSites()
      .then(async (list) => {
        setSites(list)
        const entries = await Promise.all(
          list
            .filter((s) => s.run_timestamp)
            .map(async (s) => [s.domain, await getSiteDetail(s.domain)] as const),
        )
        setDetails(Object.fromEntries(entries))
      })
      .catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
  if (sites === null) return <p className="text-sm text-slate-500">Loading…</p>

  const withHistory = sites.filter((s) => details[s.domain]?.history?.length > 1)

  if (withHistory.length === 0) {
    return <p className="text-sm italic text-slate-400">Not enough run history yet across any site for trend charts.</p>
  }

  const timestamps = [...new Set(withHistory.flatMap((s) => details[s.domain].history.map((h) => h.run_timestamp)))].sort()
  const merged = timestamps.map((ts) => {
    const row: Record<string, string | number | null> = { run_timestamp: ts }
    withHistory.forEach((s) => {
      const point = details[s.domain].history.find((h) => h.run_timestamp === ts)
      row[s.domain] = point ? point.seo_score : null
    })
    return row
  })

  return (
    <div>
      <PageHeader title="Trends" />
      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">SEO Score Across Sites</h2>
        <ResponsiveContainer width="100%" height={400}>
          <LineChart data={merged}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="run_timestamp" tick={{ fontSize: 11 }} />
            <YAxis domain={[0, 100]} />
            <Tooltip />
            <Legend />
            {withHistory.map((s, i) => (
              <Line key={s.domain} type="monotone" dataKey={s.domain} stroke={COLORS[i % COLORS.length]} connectNulls />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </Card>
    </div>
  )
}
