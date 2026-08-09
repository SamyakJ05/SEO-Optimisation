import { ReactNode } from 'react'

interface Props {
  title: string
  action?: ReactNode
}

export default function PageHeader({ title, action }: Props) {
  return (
    <div className="mb-6 flex items-center justify-between">
      <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
      {action}
    </div>
  )
}
