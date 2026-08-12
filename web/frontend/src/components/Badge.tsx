interface Props {
  value: number | null
  size?: 'sm' | 'lg'
}

export default function Badge({ value, size = 'sm' }: Props) {
  const sizeClass = size === 'lg' ? 'px-3 py-1 text-lg' : 'px-2.5 py-0.5 text-sm'
  if (value === null || value === undefined) {
    return <span className={`score-badge rounded-md bg-slate-100 font-semibold text-slate-500 ${sizeClass}`}>N/A</span>
  }
  const cls =
    value >= 80 ? 'bg-emerald-100 text-emerald-700' :
    value >= 50 ? 'bg-amber-100 text-amber-700' :
    'bg-red-100 text-red-700'
  return <span className={`score-badge rounded-md font-semibold ${sizeClass} ${cls}`}>{value.toFixed(0)}</span>
}
