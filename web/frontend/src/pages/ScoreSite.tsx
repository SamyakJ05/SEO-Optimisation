import { useEffect, useRef, useState } from 'react'
import { AdhocRun, getAdhocHistory, startAdhocRun, streamRun } from '../api'
import Badge from '../components/Badge'
import Button from '../components/Button'
import Card from '../components/Card'
import PageHeader from '../components/PageHeader'
import ReportSections from '../components/ReportSections'

export default function ScoreSite() {
  const [url, setUrl] = useState('')
  const [status, setStatus] = useState<'idle' | 'running' | 'done' | 'error' | 'disconnected'>('idle')
  const [logLines, setLogLines] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [history, setHistory] = useState<AdhocRun[] | null>(null)
  const [selected, setSelected] = useState<AdhocRun | null>(null)
  const cleanupRef = useRef<(() => void) | null>(null)

  function loadHistory() {
    getAdhocHistory().then((runs) => {
      setHistory(runs)
      if (runs.length > 0) setSelected(runs[0])
    }).catch((e) => setError(e.message))
  }

  useEffect(() => {
    loadHistory()
    return () => cleanupRef.current?.()
  }, [])

  async function handleScore() {
    setError(null)
    setLogLines([])
    setStatus('running')
    try {
      const { run_id } = await startAdhocRun(url)
      cleanupRef.current = streamRun(
        run_id,
        (line) => setLogLines((prev) => [...prev, line]),
        (exitCode) => {
          setStatus(exitCode === 0 ? 'done' : 'error')
          if (exitCode === 0) loadHistory()
        },
        () => setStatus('disconnected'),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setStatus('error')
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Score a Site" />

      <Card>
        <div className="flex gap-3">
          <input
            type="text"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="example.com"
            className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
          />
          <Button onClick={handleScore} disabled={status === 'running' || !url.trim()}>
            {status === 'running' ? 'Scoring…' : 'Score'}
          </Button>
        </div>
        {error && <p className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
        {logLines.length > 0 && (
          <pre className="mt-3 max-h-52 overflow-y-auto rounded-lg bg-slate-900 p-3 text-xs text-emerald-300">
            {logLines.join('\n')}
          </pre>
        )}
        {status === 'error' && !error && (
          <p className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">Run failed — check the log above.</p>
        )}
        {status === 'disconnected' && (
          <p className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
            Log stream disconnected — the run may still be in progress; reload to check history.
          </p>
        )}
      </Card>

      {selected && (
        <div className="space-y-6">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">{selected.domain}</h2>
            <p className="text-sm text-slate-400">Scored: {selected.run_timestamp}</p>
          </div>
          <ReportSections report={selected.report} />
        </div>
      )}

      {history && history.length > 1 && (
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-slate-900">Recently scored</h2>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-3 py-2 text-left">Domain</th>
                  <th className="px-3 py-2 text-left">Scored</th>
                  <th className="px-3 py-2 text-left">SEO</th>
                  <th className="px-3 py-2 text-left">AI Readiness</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {history.map((run) => (
                  <tr
                    key={run.id}
                    className="cursor-pointer hover:bg-slate-50"
                    onClick={() => setSelected(run)}
                  >
                    <td className="px-3 py-2">{run.domain}</td>
                    <td className="px-3 py-2 text-slate-500">{run.run_timestamp}</td>
                    <td className="px-3 py-2"><Badge value={run.report.seo} /></td>
                    <td className="px-3 py-2"><Badge value={run.report.ai_readiness} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
