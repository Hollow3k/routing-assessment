import { useSyncExternalStore } from 'react'

/** Hours after departure. Kept outside React state so dragging the slider redraws only the
    timeline and the map's weather layer, never the whole page. */
let hour = 0
const listeners = new Set<() => void>()

export const clock = {
  get: () => hour,
  set(next: number) {
    if (next === hour) return
    hour = next
    listeners.forEach((listener) => listener())
  },
  subscribe(listener: () => void) {
    listeners.add(listener)
    return () => void listeners.delete(listener)
  },
}

export const useClock = () => useSyncExternalStore(clock.subscribe, clock.get)
