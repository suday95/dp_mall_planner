import { useShallow } from 'zustand/react/shallow'
import { useStore } from '../store'
import { money } from '../format'

export default function HistoryTable() {
  const { days, open, selected } = useStore(useShallow((s) => ({
    days: s.days, open: s.openHistory, selected: s.view === 'history' ? s.hist.dayId : null,
  })))
  return (
    <section className="card">
      <div className="card-head"><h2>History</h2><span className="muted">finished days · click to open the recap</span></div>
      <div className="table-wrap">
        <table data-testid="history-table">
          <thead><tr><th>Day</th><th className="num">Total cost</th><th className="num">Lost revenue</th><th className="num">Savings vs baseline</th></tr></thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.day_id} data-testid={`history-row-${d.day_id}`} role="button" tabIndex={0}
                  className={`clickable${selected === d.day_id ? ' selected' : ''}`}
                  onClick={() => open(d.day_id)} onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && open(d.day_id)}>
                <td className="mono">{d.day_id}</td>
                <td data-testid={`history-cost-${d.day_id}`} data-value={String(d.total_cost)} className="num">{money(d.total_cost)}</td>
                <td data-testid={`history-lost-${d.day_id}`} data-value={String(d.lost_revenue)} className="num">{money(d.lost_revenue)}</td>
                <td data-testid={`history-savings-${d.day_id}`} data-value={String(d.savings_vs_baseline)}
                    className={`num ${d.savings_vs_baseline >= 0 ? 'good' : 'bad'}`}>{money(d.savings_vs_baseline)}</td>
              </tr>
            ))}
            {days.length === 0 && <tr><td colSpan={4} className="muted empty">No finished days yet</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  )
}
