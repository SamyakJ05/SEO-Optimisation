import { useEffect, useRef, useState } from 'react'
import { startRun, streamRun } from '../api'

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
    <div className="run-audit">
      <button onClick={handleClick} disabled={status === 'running'}>
        {status === 'running' ? 'Running…' : 'Run Audit'}
      </button>
      {error && <p className="error-banner">{error}</p>}
      {logLines.length > 0 && <pre className="run-log">{logLines.join('\n')}</pre>}
      {status === 'done' && <p className="success-banner">Run complete.</p>}
      {status === 'error' && !error && <p className="error-banner">Run failed — check the log above.</p>}
      {status === 'disconnected' && (
        <p className="error-banner">
          Log stream disconnected — the run may still be in progress in the background; reload
          the page to check its status.
        </p>
      )}
    </div>
  )
}
