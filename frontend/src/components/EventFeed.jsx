import { memo, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { useStore, PAGE_SIZE } from '../store'
import { clock, count, money } from '../format'

function lineText(l) {
  if (l.from_shelf == null) return `${l.item_id} ×${l.qty} ${l.sold ? '✓' : '✗ lost'}${l.refilled ? ' ↻' : ''}`
  const wh = l.qty - l.from_shelf
  return `${l.item_id} ×${l.qty} → ${l.from_shelf} shelf${wh ? ` / ${wh} wh` : ''}${l.refilled ? ' ↻' : ''}`
}

const EventRow = memo(function EventRow({ e }) {
  return (
    <li className="ev">
      <span className="ev-seq">#{e.seq}</span>
      <span className="muted ev-ts">{clock(e.ts)}</span>
      <span className={`pill ${e.type === 'online' ? 'st-online' : 'st-walkin'}`}>{e.type === 'online' ? 'Online' : 'Walk-in'}</span>
      <span className="ev-order">{e.order_id}</span>
      <span className="ev-lines">{e.lines.map(lineText).join(' · ')}</span>
      <span className={`ev-cost${e.cost ? '' : ' muted'}`}>{money(e.cost)}</span>
    </li>
  )
})

function Pager() {
  const { page, total, setPage } = useStore(useShallow((s) => ({
    page: s.hist.page, total: s.hist.summary?.events_total ?? 0, setPage: s.setPage,
  })))
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const [seq, setSeq] = useState('')
  const jump = (ev) => {
    ev.preventDefault()
    const n = parseInt(seq, 10)
    if (n >= 1) setPage(Math.floor((n - 1) / PAGE_SIZE))
  }
  return (
    <div className="pager">
      <button className="btn sm" onClick={() => setPage(0)} disabled={page === 0}>«</button>
      <button className="btn sm" onClick={() => setPage(page - 1)} disabled={page === 0}>‹</button>
      <span className="muted">page {page + 1} / {pages}</span>
      <button className="btn sm" onClick={() => setPage(page + 1)} disabled={page >= pages - 1}>›</button>
      <button className="btn sm" onClick={() => setPage(pages - 1)} disabled={page >= pages - 1}>»</button>
      <form onSubmit={jump} className="jump">
        <input aria-label="Go to event seq" type="number" min="1" placeholder="seq" value={seq} onChange={(e) => setSeq(e.target.value)} />
        <button className="btn sm" type="submit">Go</button>
      </form>
    </div>
  )
}

export default function EventFeed() {
  const { view, events } = useStore(useShallow((s) => ({ view: s.view, events: s.view === 'live' ? s.live.feed : s.hist.events })))
  return (
    <section className="card feed-card">
      <div className="card-head">
        <h2>Event feed</h2>
        <span className="muted">{view === 'live' ? 'latest 50, newest first' : `full ledger · ${count(PAGE_SIZE)} per page`}</span>
      </div>
      {view === 'history' && <Pager />}
      <ul data-testid="event-feed" className="feed">
        {events.length === 0 && <li className="muted empty">No events yet</li>}
        {events.map((e) => <EventRow key={e.seq} e={e} />)}
      </ul>
    </section>
  )
}
