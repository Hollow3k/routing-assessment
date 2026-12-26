export const HOUR_MS = 3_600_000

export function duration(seconds: number) {
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (!hours) return `${rest} min`
  return rest ? `${hours} h ${rest} min` : `${hours} h`
}

export const miles = (value: number) => Math.round(value).toLocaleString('en-US')

const formatters = new Map<string, Intl.DateTimeFormat>()

function format(time: string | number, zone: string, options: Intl.DateTimeFormatOptions) {
  const key = zone + JSON.stringify(options)
  let formatter = formatters.get(key)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('en-US', { ...options, timeZone: zone })
    formatters.set(key, formatter)
  }
  return formatter.format(new Date(time))
}

/** 2:30 PM */
export const clockTime = (time: string | number, zone: string) =>
  format(time, zone, { hour: 'numeric', minute: '2-digit' })

/** Mon 2:30 PM */
export const dayTime = (time: string | number, zone: string) =>
  `${format(time, zone, { weekday: 'short' })} ${clockTime(time, zone)}`

/** Mon, Dec 28, 2:30 PM */
export const fullTime = (time: string | number, zone: string) =>
  `${format(time, zone, { weekday: 'short', month: 'short', day: 'numeric' })}, ${clockTime(time, zone)}`

/** CST */
export const zoneName = (time: string | number, zone: string) =>
  format(time, zone, { timeZoneName: 'short' }).split(' ').at(-1)!

/** "2:10 PM" or "2:10 – 3:05 PM", with days when they differ. */
export function timeRange(from: string, to: string, zone: string) {
  const start = dayTime(from, zone)
  const end = dayTime(to, zone)
  if (start === end) return start
  return start.slice(0, 3) === end.slice(0, 3) ? `${start} – ${clockTime(to, zone)}` : `${start} – ${end}`
}

/** "Dallas, Texas, United States" becomes "Dallas". */
export const shortPlace = (label: string) => label.split(',')[0]

/** The wall clock in a time zone, like 2027-01-05T08:00. */
export function wallTime(time: string | number, zone: string) {
  return format(time, zone, {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).replace(/(\d+)\/(\d+)\/(\d+), (\d+:\d+)/, '$3-$1-$2T$4')
}

/** Parts of a wall-clock date or time, which is already local and must not be shifted again. */
export const wallClock = (wall: string) => clockTime(`${wall}Z`, 'UTC')
export const wallDay = (wall: string) =>
  format(wall.slice(0, 10), 'UTC', { weekday: 'short', month: 'short', day: 'numeric' })
export const wallMonth = (wall: string) => format(wall.slice(0, 10), 'UTC', { month: 'short' })
export const wallDate = (wall: string) => Number(wall.slice(8, 10))

export const routeName = (index: number) => String.fromCharCode(65 + index)
