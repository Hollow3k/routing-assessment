import type { Route } from '../lib/api'

const radians = Math.PI / 180

function distance([lon1, lat1]: number[], [lon2, lat2]: number[]) {
  const x = (lon2 - lon1) * Math.cos(((lat1 + lat2) / 2) * radians)
  return Math.hypot(x, lat2 - lat1)
}

/** Position of `value` in a rising list, as [index, fraction to the next item]. */
function locate(list: number[], value: number): [number, number] {
  let low = 0
  let high = list.length - 1
  while (high - low > 1) {
    const middle = (low + high) >> 1
    if (list[middle] <= value) low = middle
    else high = middle
  }
  const span = list[high] - list[low]
  return [low, span ? Math.min(1, Math.max(0, (value - list[low]) / span)) : 0]
}

const mix = (a: number, b: number, t: number) => a + (b - a) * t

/** Where the truck is at any hour, following the road and each checkpoint's ETA. */
export function truckPath(route: Route, departure: string) {
  const start = Date.parse(departure)
  const line = route.segments.flatMap((segment) => segment.coordinates)
  const along = [0]
  for (let i = 1; i < line.length; i++) along.push(along[i - 1] + distance(line[i - 1], line[i]))
  const perMile = along.at(-1)! / route.distance_miles
  const times = route.checkpoints.map((point) => (Date.parse(point.eta) - start) / 3_600_000)

  return (hour: number) => {
    const [c, ct] = locate(times, hour)
    const next = route.checkpoints[Math.min(c + 1, route.checkpoints.length - 1)]
    const mile = mix(route.checkpoints[c].mile, next.mile, ct)
    const [i, t] = locate(along, mile * perMile)
    const a = line[i]
    const b = line[Math.min(i + 1, line.length - 1)]
    return {
      mile,
      position: [mix(a[0], b[0], t), mix(a[1], b[1], t)] as [number, number],
      arrived: hour >= times.at(-1)!,
    }
  }
}
