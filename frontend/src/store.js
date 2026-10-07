import { create } from 'zustand'
import * as api from './api'

export const PAGE_SIZE = 200
const FEED_SIZE = 50

const same = (a, b) =>
  a && b && a.day_id === b.day_id && a.status === b.status && a.events_processed === b.events_processed

export const useStore = create((set, get) => ({
  view: 'live', // 'live' | 'history'
  conn: 'ok', // 'ok' | 'error'
  live: { summary: null, series: null, feed: [] },
  hist: { dayId: null, summary: null, series: null, page: 0, events: [], startedFrom: null },
  days: [],
  search: '',
  sortLost: false,
  ticks: 0,

  // One polling step. Writes the store at most once, and not at all when nothing changed.
  async tick(signal) {
    const st = get()
    const ticks = st.ticks + 1
    try {
      if (st.view === 'history') {
        const summary = await api.getSummary('current', signal)
        const prev = st.live.summary
        set({ conn: 'ok', ticks, ...(same(prev, summary) ? {} : { live: { ...st.live, summary } }) })
        if (summary.status === 'finished' && prev?.status !== 'finished') get().refreshDays()
        // a new day started while the owner was looking at history: show it
        if (summary.status === 'running' && summary.day_id !== st.hist.startedFrom) get().backToLive()
        return
      }
      const [summary, series, feed] = await Promise.all([
        api.getSummary('current', signal),
        api.getSeries('current', signal),
        api.getTail('current', FEED_SIZE, signal),
      ])
      const prev = st.live.summary
      if (same(prev, summary)) set(st.conn === 'ok' ? { ticks } : { conn: 'ok', ticks })
      else set({ live: { summary, series, feed }, conn: 'ok', ticks })
      const dayChanged = !prev || prev.day_id !== summary.day_id
      const justFinished = summary.status === 'finished' && prev?.status !== 'finished'
      if (dayChanged || justFinished || ticks % 10 === 0) get().refreshDays()
    } catch (e) {
      if (e.name !== 'AbortError') set({ conn: 'error', ticks })
    }
  },

  async refreshDays() {
    try {
      set({ days: await api.getDays() })
    } catch {
      set({ conn: 'error' })
    }
  },

  async openHistory(dayId) {
    try {
      const [summary, series, events] = await Promise.all([
        api.getSummary(dayId),
        api.getSeries(dayId),
        api.getPage(dayId, 0, PAGE_SIZE),
      ])
      const startedFrom = get().live.summary?.day_id ?? null
      set({ view: 'history', hist: { dayId, summary, series, page: 0, events, startedFrom } })
    } catch {
      set({ conn: 'error' })
    }
  },

  async setPage(page) {
    const { hist } = get()
    const pages = Math.max(1, Math.ceil((hist.summary?.events_total ?? 0) / PAGE_SIZE))
    const p = Math.min(Math.max(0, page), pages - 1)
    try {
      // seq is contiguous 1..N, so page p starts after seq p*PAGE_SIZE
      const events = await api.getPage(hist.dayId, p * PAGE_SIZE, PAGE_SIZE)
      set({ hist: { ...get().hist, page: p, events } })
    } catch {
      set({ conn: 'error' })
    }
  },

  backToLive: () => set({ view: 'live' }),
  setSearch: (search) => set({ search }),
  setSortLost: (sortLost) => set({ sortLost }),
}))

// The data the page is currently showing (live day or the selected historical day).
export const shown = (s) => (s.view === 'live' ? s.live : s.hist)
