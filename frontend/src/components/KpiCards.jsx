import { memo } from 'react'
import { useStore, shown } from '../store'
import { count, money } from '../format'

const Kpi = memo(function Kpi({ testid, label, value, kind = 'money', hero, tone, note }) {
  return (
    <div className={`kpi${hero ? ' hero' : ''}${tone ? ` tone-${tone}` : ''}`}>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value" data-testid={testid} data-value={String(value)}>
        {kind === 'money' ? money(value) : count(value)}
      </div>
      {note && <div className="kpi-note">{note}</div>}
    </div>
  )
})

export default function KpiCards() {
  const s = useStore((st) => shown(st).summary)
  const t = s?.totals ?? {}, b = s?.baseline ?? {}
  const v = (x) => x ?? 0
  const savings = v(s?.savings_vs_baseline)
  const pctSaved = b.total_cost > 0 ? `${((100 * savings) / b.total_cost).toFixed(1)}% vs baseline` : ''
  return (
    <section className="kpis" aria-label="Key figures">
      <div className="kpi-group">
        <h2>Our cost</h2>
        <div className="kpi-grid">
          <Kpi hero testid="kpi-total-cost" label="Total cost" value={v(t.total_cost)} />
          <Kpi testid="kpi-refill-cost" label="Refill cost" value={v(t.refill_cost)} />
          <Kpi testid="kpi-online-pull-cost" label="Online pull cost" value={v(t.online_pull_cost)} />
          <Kpi testid="kpi-lost-revenue" label="Lost revenue" value={v(t.lost_revenue)} />
        </div>
      </div>
      <div className="kpi-group">
        <h2>vs baseline</h2>
        <div className="kpi-grid">
          <Kpi hero testid="kpi-savings" label="Savings" value={savings} tone={savings >= 0 ? 'good' : 'bad'} note={pctSaved} />
          <Kpi testid="kpi-baseline-cost" label="Baseline (cheaper)" value={v(b.total_cost)} />
          <Kpi testid="kpi-baseline-shelf-first" label="Shelf-first" value={v(b.shelf_first_cost)} />
          <Kpi testid="kpi-baseline-inventory-only" label="Inventory-only" value={v(b.inventory_only_cost)} />
        </div>
      </div>
      <div className="kpi-group">
        <h2>Volume</h2>
        <div className="kpi-grid three">
          <Kpi testid="kpi-gross-revenue" label="Gross revenue" value={v(t.gross_revenue)} />
          <Kpi testid="kpi-refill-count" label="Refills" value={v(t.refill_count)} kind="count" />
          <Kpi testid="kpi-units-lost" label="Units lost" value={v(t.units_lost)} kind="count" />
        </div>
      </div>
    </section>
  )
}
