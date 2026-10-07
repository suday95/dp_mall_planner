// Integer math only: money arrives as integer paise and is never turned into a float for display.
const group = new Intl.NumberFormat('en-IN')

export const count = (n) => group.format(n ?? 0)

export function money(paise) {
  const p = paise ?? 0
  const abs = Math.abs(p)
  return `${p < 0 ? '−' : ''}₹${group.format(Math.trunc(abs / 100))}.${String(abs % 100).padStart(2, '0')}`
}

export function moneyShort(paise) {
  const r = (paise ?? 0) / 100 // axis labels only
  if (Math.abs(r) >= 1e7) return `₹${(r / 1e7).toFixed(2)} Cr`
  if (Math.abs(r) >= 1e5) return `₹${(r / 1e5).toFixed(1)} L`
  return `₹${group.format(Math.round(r))}`
}

export function clock(ts) {
  const h = Math.floor(ts / 3600), m = Math.floor((ts % 3600) / 60), s = ts % 60
  return [h, m, s].map((x) => String(x).padStart(2, '0')).join(':')
}

export const percent = (done, total) => (total > 0 ? Math.floor((100 * done) / total) : 0)
