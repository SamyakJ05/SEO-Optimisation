import { HTMLAttributes } from 'react'

export default function Card({ className = '', ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div className={`app-card rounded-xl border border-slate-200 bg-white p-6 shadow-sm ${className}`} {...rest} />
}
