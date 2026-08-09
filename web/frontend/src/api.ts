export interface SiteScores {
  performance: number | null
  seo: number | null
  ai_readiness: number | null
  ui_ux: number | null
  policy: number | null
}

export interface SiteSummary {
  domain: string
  display_name: string
  run_timestamp: string | null
  scores: SiteScores
  broken_link_count: number | null
}

export interface SiteDetail {
  domain: string
  run_timestamp: string
  report: Record<string, any>
  history: Array<{
    run_timestamp: string
    performance_score: number | null
    seo_score: number
    ai_readiness_score: number
    broken_link_count: number
  }>
}

export interface Issue {
  domain: string
  type: string
  severity: string
  detail: string
}

async function getJSON<T>(url: string): Promise<T> {
  const resp = await fetch(url)
  if (!resp.ok) {
    throw new Error(`${url} failed: ${resp.status}`)
  }
  return resp.json()
}

export function listSites(): Promise<SiteSummary[]> {
  return getJSON('/api/sites')
}

export function getSiteDetail(domain: string): Promise<SiteDetail> {
  return getJSON(`/api/sites/${encodeURIComponent(domain)}`)
}

export function listIssues(): Promise<Issue[]> {
  return getJSON('/api/issues')
}

export async function startRun(): Promise<{ run_id: string }> {
  const resp = await fetch('/api/runs', { method: 'POST' })
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `start run failed: ${resp.status}`)
  }
  return resp.json()
}

export function streamRun(
  runId: string,
  onLog: (line: string) => void,
  onDone: (exitCode: number) => void,
  onError: () => void,
) {
  const source = new EventSource(`/api/runs/${runId}/stream`)
  source.addEventListener('log', (e) => onLog((e as MessageEvent).data))
  source.addEventListener('done', (e) => {
    onDone(Number((e as MessageEvent).data))
    source.close()
  })
  source.onerror = () => {
    source.close()
    onError()
  }
  return () => source.close()
}

export interface Schedule {
  domain: string
  display_name: string
  enabled: boolean
  frequency: 'daily' | 'weekly'
  time_of_day: string
  day_of_week: number | null
  last_scheduled_run_at: string | null
}

export function listSchedules(): Promise<Schedule[]> {
  return getJSON('/api/schedules')
}

export async function updateSchedule(domain: string, update: {
  enabled: boolean
  frequency: 'daily' | 'weekly'
  time_of_day: string
  day_of_week: number | null
}): Promise<void> {
  const resp = await fetch(`/api/schedules/${encodeURIComponent(domain)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(update),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `update schedule failed: ${resp.status}`)
  }
}
