import type { Place } from './api'
import { HOUR_MS, wallTime } from './format'

const DAY_MS = 24 * HOUR_MS
const QUARTER_MS = HOUR_MS / 4
/** Last forecast day, counted from today in UTC. Matches FORECAST_DAYS on the server. */
const FORECAST_DAYS = 15
/** Straight-line speed of a truck trip, allowing for bends in the road. Errs on the slow side. */
const DIRECT_MPH = 50

export const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone

function directMiles(a: Place, b: Place) {
  const rad = Math.PI / 180
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2
  return 7918 * Math.asin(Math.sqrt(h))
}

/** First and last departure with a forecast for the whole drive, as wall-clock times at the
    origin. The server makes the final check once it knows the real drive time. */
export function forecastWindow(origin: Place | null, destination: Place | null, now: number) {
  const zone = origin?.time_zone ?? browserZone
  const drive = origin && destination ? (directMiles(origin, destination) / DIRECT_MPH) * HOUR_MS : 0
  const today = Math.floor(now / DAY_MS) * DAY_MS
  const lastDeparture = today + FORECAST_DAYS * DAY_MS - 1
  const lastArrival = today + (FORECAST_DAYS + 1) * DAY_MS - 1
  const latest = Math.min(lastDeparture, lastArrival - drive - HOUR_MS)
  return {
    min: wallTime(Math.ceil(now / QUARTER_MS) * QUARTER_MS, zone),
    max: wallTime(Math.floor(latest / QUARTER_MS) * QUARTER_MS, zone),
  }
}
