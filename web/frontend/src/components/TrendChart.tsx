import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'

interface HistoryPoint {
  run_timestamp: string
  performance_score: number | null
  seo_score: number
  ai_readiness_score: number
  broken_link_count: number
}

interface Props {
  history: HistoryPoint[]
}

export default function TrendChart({ history }: Props) {
  if (history.length < 2) {
    return <p className="text-sm italic text-slate-400">Not enough history yet for a trend chart.</p>
  }
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={history}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="run_timestamp" tick={{ fontSize: 11 }} />
        <YAxis domain={[0, 100]} />
        <Tooltip />
        <Legend />
        <Line type="monotone" dataKey="seo_score" name="SEO" stroke="#2563eb" />
        <Line type="monotone" dataKey="ai_readiness_score" name="AI Readiness" stroke="#16a34a" />
        <Line type="monotone" dataKey="performance_score" name="Performance" stroke="#d97706" connectNulls />
      </LineChart>
    </ResponsiveContainer>
  )
}
