interface Props {
  value: number | null
}

export default function ScoreBadge({ value }: Props) {
  if (value === null || value === undefined) {
    return <span className="badge badge-na">N/A</span>
  }
  const cls = value >= 80 ? 'badge-green' : value >= 50 ? 'badge-amber' : 'badge-red'
  return <span className={`badge ${cls}`}>{value.toFixed(0)}</span>
}
