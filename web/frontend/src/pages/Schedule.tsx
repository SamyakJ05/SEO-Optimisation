import { useEffect, useState } from 'react'
import { listSchedules, updateSchedule, Schedule } from '../api'
import PageHeader from '../components/PageHeader'

const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export default function SchedulePage() {
  const [schedules, setSchedules] = useState<Schedule[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [savingDomain, setSavingDomain] = useState<string | null>(null)

  useEffect(() => {
    listSchedules().then(setSchedules).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
  if (schedules === null) return <p className="text-sm text-slate-500">Loading…</p>

  async function handleChange(domain: string, patch: Partial<Schedule>) {
    const current = schedules!.find((s) => s.domain === domain)!
    const updated = { ...current, ...patch }
    setSchedules(schedules!.map((s) => (s.domain === domain ? updated : s)))
    setSavingDomain(domain)
    try {
      await updateSchedule(domain, {
        enabled: updated.enabled,
        frequency: updated.frequency,
        time_of_day: updated.time_of_day,
        day_of_week: updated.frequency === 'weekly' ? (updated.day_of_week ?? 0) : null,
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSavingDomain(null)
    }
  }

  const inputClass = 'rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700'

  return (
    <div>
      <PageHeader title="Schedule" />
      <p className="mb-6 -mt-3 text-sm italic text-slate-400">
        Runs only while this server is running — no external cron needed, but a closed app
        or sleeping machine means a scheduled run is simply skipped, not caught up.
      </p>
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
            <tr>
              <th className="px-3 py-2 text-left">Site</th>
              <th className="px-3 py-2 text-left">Enabled</th>
              <th className="px-3 py-2 text-left">Frequency</th>
              <th className="px-3 py-2 text-left">Time</th>
              <th className="px-3 py-2 text-left">Day</th>
              <th className="px-3 py-2 text-left">Last scheduled run</th>
              <th className="px-3 py-2 text-left">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {schedules.map((s) => (
              <tr key={s.domain} className="hover:bg-slate-50">
                <td className="px-3 py-2 font-medium text-slate-900">{s.display_name}</td>
                <td className="px-3 py-2">
                  <input
                    type="checkbox"
                    checked={s.enabled}
                    onChange={(e) => handleChange(s.domain, { enabled: e.target.checked })}
                    className="h-4 w-4 rounded border-slate-300 accent-indigo-600"
                  />
                </td>
                <td className="px-3 py-2">
                  <select
                    className={inputClass}
                    value={s.frequency}
                    onChange={(e) => handleChange(s.domain, { frequency: e.target.value as 'daily' | 'weekly' })}
                  >
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                  </select>
                </td>
                <td className="px-3 py-2">
                  <input
                    type="time"
                    className={inputClass}
                    value={s.time_of_day}
                    onChange={(e) => handleChange(s.domain, { time_of_day: e.target.value })}
                  />
                </td>
                <td className="px-3 py-2">
                  {s.frequency === 'weekly' ? (
                    <select
                      className={inputClass}
                      value={s.day_of_week ?? 0}
                      onChange={(e) => handleChange(s.domain, { day_of_week: Number(e.target.value) })}
                    >
                      {DAY_NAMES.map((name, i) => (
                        <option key={i} value={i}>{name}</option>
                      ))}
                    </select>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>
                <td className="px-3 py-2 text-slate-600">{s.last_scheduled_run_at ?? <span className="italic text-slate-400">Never</span>}</td>
                <td className="px-3 py-2 text-xs text-slate-500">{savingDomain === s.domain ? 'Saving…' : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
