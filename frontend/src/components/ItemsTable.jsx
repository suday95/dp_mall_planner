import { memo, useMemo } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { useStore, shown } from '../store'
import { count, money } from '../format'

const ItemRow = memo(function ItemRow({ id, name, category, shelf, cap, lost, unitsLost, refills, pulled, pullCost, refillCost }) {
  const fill = cap ? Math.round((100 * shelf) / cap) : 0
  return (
    <tr data-testid={`item-row-${id}`}>
      <td className="mono">{id}</td>
      <td>{name}<div className="muted small">{category}</div></td>
      <td data-testid={`item-shelf-${id}`} data-value={String(shelf)} className="num">
        <div className="shelf"><span className="shelf-bar"><span style={{ width: `${fill}%` }} /></span>{count(shelf)}<span className="muted">/{count(cap)}</span></div>
      </td>
      <td data-testid={`item-lost-${id}`} data-value={String(lost)} className={`num${lost ? ' bad' : ''}`}>{money(lost)}</td>
      <td className="num muted">{count(unitsLost)}</td>
      <td data-testid={`item-refills-${id}`} data-value={String(refills)} className="num">{count(refills)}</td>
      <td data-testid={`item-pulled-${id}`} data-value={String(pulled)} className="num">{count(pulled)}</td>
      <td className="num muted">{money(pullCost)}</td>
      <td className="num muted">{money(refillCost)}</td>
    </tr>
  )
})

export default function ItemsTable() {
  const { items, search, sortLost, setSearch, setSortLost } = useStore(useShallow((s) => ({
    items: shown(s).summary?.items, search: s.search, sortLost: s.sortLost, setSearch: s.setSearch, setSortLost: s.setSortLost,
  })))
  const rows = useMemo(() => {
    const q = search.trim().toLowerCase()
    const list = (items ?? []).filter((i) => !q || i.item_id.toLowerCase().includes(q) || (i.name ?? '').toLowerCase().includes(q))
    return sortLost
      ? [...list].sort((a, b) => b.lost_revenue - a.lost_revenue || a.item_id.localeCompare(b.item_id))
      : list
  }, [items, search, sortLost])

  return (
    <section className="card">
      <div className="card-head">
        <h2>Items</h2>
        <div className="controls">
          <input data-testid="item-search" type="search" placeholder="Search id or name…" aria-label="Search items"
                 value={search} onChange={(e) => setSearch(e.target.value)} />
          <button data-testid="sort-lost" className={`btn${sortLost ? ' active' : ''}`} aria-pressed={sortLost}
                  onClick={() => setSortLost(true)}>Sort by lost revenue ↓</button>
        </div>
      </div>
      <div className="table-wrap">
        <table data-testid="items-table">
          <thead>
            <tr>
              <th><button className="th-btn" onClick={() => setSortLost(false)} title="Sort by item id">Item</button></th>
              <th>Name</th><th className="num">Shelf</th><th className="num">Lost revenue</th><th className="num">Units lost</th>
              <th className="num">Refills</th><th className="num">Pulled</th><th className="num">Pull cost</th><th className="num">Refill cost</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((i) => (
              <ItemRow key={i.item_id} id={i.item_id} name={i.name} category={i.category} shelf={i.shelf_qty}
                       cap={i.initial_shelf_qty} lost={i.lost_revenue} unitsLost={i.units_lost} refills={i.refill_count}
                       pulled={i.units_pulled} pullCost={i.pull_cost} refillCost={i.refill_cost} />
            ))}
            {rows.length === 0 && <tr><td colSpan={9} className="muted empty">{items?.length ? 'No items match' : 'No day loaded'}</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  )
}
