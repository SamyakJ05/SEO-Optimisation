import { ReactNode } from 'react'

interface Props {
  title: string
  action?: ReactNode
}

export default function PageHeader({ title, action }: Props) {
  return (
    <div className="app-page-header">
      <div>
        <p className="app-eyebrow"><span className="pulse-dot" />SignalScan workspace</p>
        <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
      </div>
      {action}
    </div>
  )
}
