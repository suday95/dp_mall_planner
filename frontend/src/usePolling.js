import { useEffect } from 'react'
import { useStore } from './store'

// 1 Hz setTimeout chain: never overlapping, first tick immediately (reload-safe), cleaned up on unmount.
export function usePolling(intervalMs = 1000) {
  useEffect(() => {
    let stopped = false
    let timer
    let ctrl
    const run = async () => {
      const started = Date.now()
      ctrl = new AbortController()
      await useStore.getState().tick(ctrl.signal)
      if (!stopped) timer = setTimeout(run, Math.max(0, intervalMs - (Date.now() - started)))
    }
    run()
    return () => {
      stopped = true
      clearTimeout(timer)
      ctrl?.abort()
    }
  }, [intervalMs])
}
