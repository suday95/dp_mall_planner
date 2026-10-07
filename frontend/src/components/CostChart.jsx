import { useEffect, useRef } from 'react'
import uPlot from 'uplot'
import { useStore, shown } from '../store'
import { count, money, moneyShort } from '../format'

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()

export default function CostChart() {
  const series = useStore((s) => shown(s).series)
  const box = useRef(null)
  const plot = useRef(null)

  useEffect(() => { // create once; data updates go through setData (no React re-render of the canvas)
    const el = box.current
    plot.current = new uPlot({
      width: el.clientWidth || 600,
      height: 260,
      legend: { live: true },
      cursor: { drag: { x: false, y: false } },
      scales: { x: { time: false } },
      axes: [
        { stroke: css('--muted'), grid: { stroke: css('--grid') }, values: (u, v) => v.map(count), label: 'events processed' },
        { stroke: css('--muted'), grid: { stroke: css('--grid') }, size: 80, values: (u, v) => v.map(moneyShort) },
      ],
      series: [
        { label: 'Event', value: (u, v) => (v == null ? '—' : count(v)) },
        { label: 'Ours', stroke: css('--accent'), width: 2, value: (u, v) => (v == null ? '—' : money(v)) },
        { label: 'Baseline (cheaper)', stroke: css('--muted'), width: 2, dash: [6, 4], value: (u, v) => (v == null ? '—' : money(v)) },
      ],
    }, [[], [], []], el)
    const ro = new ResizeObserver(() => plot.current?.setSize({ width: el.clientWidth, height: 260 }))
    ro.observe(el)
    return () => { ro.disconnect(); plot.current?.destroy(); plot.current = null }
  }, [])

  useEffect(() => {
    plot.current?.setData(series ? [series.seq, series.ours, series.base] : [[], [], []])
  }, [series])

  const empty = !series || series.seq.length === 0
  return (
    <section className="card chart-card">
      <div className="card-head"><h2>Cumulative cost</h2><span className="muted">ours vs cheaper baseline</span></div>
      <div data-testid="cost-chart" className="chart" ref={box}>
        {empty && <div className="chart-empty muted">No events processed yet</div>}
      </div>
    </section>
  )
}
