import { useShallow } from 'zustand/react/shallow'
import { useStore, shown } from '../store'
import { count, percent } from '../format'

export default function Header() {
  const h = useStore(
    useShallow((s) => {
      const x = shown(s).summary
      return {
        view: s.view, conn: s.conn, backToLive: s.backToLive,
        dayId: x?.day_id ?? '', status: x?.status ?? 'idle',
        done: x?.events_processed ?? 0, total: x?.events_total ?? 0,
      }
    }),
  )
  const pct = percent(h.done, h.total)
  return (
    <header className="header">
      <div className="brand">
        <span className="logo" aria-hidden="true" />
        <div>
          <div className="brand-name">Mall Operations</div>
          <div className="brand-sub">{h.view === 'live' ? 'Live simulation' : 'Historical recap'}</div>
        </div>
      </div>
      <div className="head-day">
        <span className="muted">Day</span>
        <strong data-testid="day-id">{h.dayId || '—'}</strong>
        <span data-testid="run-status" className={`pill st-${h.status}`}>{h.status}</span>
      </div>
      <div className="head-progress">
        <div data-testid="progress" data-value={String(pct)} className="bar" role="progressbar"
             aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Events processed">
          <span style={{ width: `${pct}%` }} />
        </div>
        <span className="muted">{count(h.done)} / {count(h.total)} events · {pct}%</span>
      </div>
      <div className="head-actions">
        {h.conn === 'error' && <span className="pill st-error">connection lost</span>}
        {h.view === 'history' && <button className="btn" onClick={h.backToLive}>← Back to live</button>}
      </div>
    </header>
  )
}
