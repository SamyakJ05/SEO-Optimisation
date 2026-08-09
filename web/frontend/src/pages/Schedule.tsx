import { useEffect, useState } from 'react'
import { listSchedules, updateSchedule, Schedule } from '../api'

const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export default function SchedulePage() {
  const [schedules, setSchedules] = useState<Schedule[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [savingDomain, setSavingDomain] = useState<string | null>(null)

  useEffect(() => {
    listSchedules().then(setSchedules).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error-banner">{error}</p>
  if (schedules === null) return <p>Loading…</p>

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

  return (
    <div>
      <h1>Schedule</h1>
      <p className="empty-state">
        Runs only while this server is running — no external cron needed, but a closed app
        or sleeping machine means a scheduled run is simply skipped, not caught up.
      </p>
      <table>
        <thead>
          <tr>
            <th>Site</th>
            <th>Enabled</th>
            <th>Frequency</th>
            <th>Time</th>
            <th>Day</th>
            <th>Last scheduled run</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {schedules.map((s) => (
            <tr key={s.domain}>
              <td>{s.display_name}</td>
              <td>
                <input
                  type="checkbox"
                  checked={s.enabled}
                  onChange={(e) => handleChange(s.domain, { enabled: e.target.checked })}
                />
              </td>
              <td>
                <select
                  value={s.frequency}
                  onChange={(e) => handleChange(s.domain, { frequency: e.target.value as 'daily' | 'weekly' })}
                >
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                </select>
              </td>
              <td>
                <input
                  type="time"
                  value={s.time_of_day}
                  onChange={(e) => handleChange(s.domain, { time_of_day: e.target.value })}
                />
              </td>
              <td>
                {s.frequency === 'weekly' ? (
                  <select
                    value={s.day_of_week ?? 0}
                    onChange={(e) => handleChange(s.domain, { day_of_week: Number(e.target.value) })}
                  >
                    {DAY_NAMES.map((name, i) => (
                      <option key={i} value={i}>{name}</option>
                    ))}
                  </select>
                ) : (
                  <span className="empty-state">—</span>
                )}
              </td>
              <td>{s.last_scheduled_run_at ?? <span className="empty-state">Never</span>}</td>
              <td>{savingDomain === s.domain ? 'Saving…' : ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
