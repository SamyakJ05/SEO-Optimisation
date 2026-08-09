import { useEffect, useRef, useState } from 'react'
import { startRun, streamRun } from '../api'
import Button from './Button'

export default function RunAuditButton() {
  const [status, setStatus] = useState<'idle' | 'running' | 'done' | 'error' | 'disconnected'>('idle')
  const [logLines, setLogLines] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const cleanupRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    return () => {
      cleanupRef.current?.()
    }
  }, [])

  async function handleClick() {
    setError(null)
    setLogLines([])
    setStatus('running')
    try {
      const { run_id } = await startRun()
      cleanupRef.current = streamRun(
        run_id,
        (line) => setLogLines((prev) => [...prev, line]),
        (exitCode) => setStatus(exitCode === 0 ? 'done' : 'error'),
        () => setStatus('disconnected'),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setStatus('error')
    }
  }

  return (
    <div>
      <Button onClick={handleClick} disabled={status === 'running'}>
        {status === 'running' ? 'Running…' : 'Run Audit'}
      </Button>
      {error && <p className="mt-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
      {logLines.length > 0 && (
        <pre className="mt-2 max-h-52 overflow-y-auto rounded-lg bg-slate-900 p-3 text-xs text-emerald-300">
          {logLines.join('\n')}
        </pre>
      )}
      {status === 'done' && <p className="mt-2 rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-700">Run complete.</p>}
      {status === 'error' && !error && (
        <p className="mt-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">Run failed — check the log above.</p>
      )}
      {status === 'disconnected' && (
        <p className="mt-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          Log stream disconnected — the run may still be in progress in the background; reload
          the page to check its status.
        </p>
      )}
    </div>
  )
}
