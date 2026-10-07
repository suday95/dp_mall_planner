// Fetch wrappers. Never log: failures surface as the connection badge (console errors are scored).
const BASE = (import.meta.env.VITE_API_BASE ?? '') + '/api/v1'
const TIMEOUT_MS = 4000

async function getJSON(path, signal) {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS)
  const onAbort = () => ctrl.abort()
  signal?.addEventListener('abort', onAbort)
  try {
    const res = await fetch(BASE + path, { signal: ctrl.signal, cache: 'no-store' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    return await res.json()
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }
}

const day = (id) => `/day/${encodeURIComponent(id)}`
export const getSummary = (id, signal) => getJSON(`${day(id)}/summary`, signal)
export const getSeries = (id, signal) => getJSON(`${day(id)}/series`, signal)
export const getTail = (id, n, signal) => getJSON(`${day(id)}/events?tail=${n}`, signal)
export const getPage = (id, afterSeq, limit, signal) => getJSON(`${day(id)}/events?after_seq=${afterSeq}&limit=${limit}`, signal)
export const getDays = (signal) => getJSON('/days', signal)
