interface Props {
  value: number | null
}

export default function Badge({ value }: Props) {
  if (value === null || value === undefined) {
    return <span className="rounded-md bg-slate-100 px-2.5 py-0.5 text-sm font-semibold text-slate-500">N/A</span>
  }
  const cls =
    value >= 80 ? 'bg-emerald-100 text-emerald-700' :
    value >= 50 ? 'bg-amber-100 text-amber-700' :
    'bg-red-100 text-red-700'
  return <span className={`rounded-md px-2.5 py-0.5 text-sm font-semibold ${cls}`}>{value.toFixed(0)}</span>
}
