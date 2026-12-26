export type LevelKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel' | 'unknown'
export type Status = 'clear' | 'caution' | 'blocked' | 'incomplete'
export type Spacing = 10 | 25 | 50

export type Place = { label: string; lat: number; lon: number; time_zone?: string }

export type TripRequest = {
  origin: Place
  destination: Place
  /** Local time at the origin, or an exact time when it ends in Z. */
  departure: string
  load_weight_lb: number
  spacing_miles: Spacing
  flex_days: number
  flex_hours: number
}

export type Problem = {
  level: LevelKey
  condition: 'wind' | 'rain' | 'snow'
  peak: number
  unit: string
  miles: [number, number]
  eta: [string, string]
  reason: string
}

export type Checkpoint = {
  mile: number
  lat: number
  lon: number
  eta: string
  level: LevelKey
  wind: number | null
  gust: number | null
  rain: number | null
  snow: number | null
  reasons: string[]
}

export type Route = {
  id: string
  distance_miles: number
  duration_seconds: number
  arrival: string
  extra_miles: number
  extra_seconds: number
  status: Status
  worst_level: LevelKey
  miles_by_level: Record<LevelKey, number>
  problems: Problem[]
  segments: { level: LevelKey; coordinates: [number, number][] }[]
  checkpoints: Checkpoint[]
}

export type Option = {
  route_id: string
  shift_hours: number
  departure: string
  arrival: string
  duration_seconds: number
  status: Status
  worst_level: LevelKey
  arrives_before_recommended: boolean
}

export type Trip = {
  id: string
  origin: Place & { time_zone: string }
  destination: Place & { time_zone: string }
  departure: string
  load_weight_lb: number
  spacing_miles: Spacing
  outcome: 'recommended' | 'no_safe_route'
  recommended_route_id: string | null
  fastest_route_id: string
  explanation: string
  routes_checked: number
  routes: Route[]
  best_option: Option | null
  wait_for_fastest: Option | null
  next_safe_departure: Option | null
  warnings: string[]
  /** Set when missing weather is worth asking for again. */
  retry_after_seconds: number | null
}

type Series = (number | null)[]

export type HeatCell = {
  lat: number
  lon: number
  intensity: Series
  wind: Series
  rain: Series
  snow: Series
}

export type Heatmap = {
  times: string[]
  cell_size: { miles: number; lat: number; lon: number }
  cells: HeatCell[]
  retry_after_seconds: number | null
}

export type DepartureHour = {
  shift_hours: number
  departure: string
  status: Status
  worst_level: LevelKey
  duration_seconds: number | null
}

export class ApiError extends Error {
  fields: Record<string, unknown>

  constructor(message: string, fields: Record<string, unknown> = {}) {
    super(message)
    this.fields = fields
  }
}

const BASE = import.meta.env.VITE_API_URL ?? ''

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE}/api/${path}`, init)
  } catch (error) {
    if ((error as Error).name === 'AbortError') throw error
    throw new ApiError('Could not reach the server. Check your connection and try again.')
  }
  const body = await response.json().catch(() => null)
  if (!response.ok || !body) {
    throw new ApiError(
      body?.error?.message ?? 'The server had a problem. Please try again.',
      body?.error?.fields,
    )
  }
  return body as T
}

export const searchPlaces = (text: string, signal: AbortSignal) =>
  request<{ places: Place[] }>(`geocode?q=${encodeURIComponent(text)}`, { signal }).then(
    (body) => body.places,
  )

/** The name of a point clicked on the map. */
export const placeAt = (lat: number, lon: number, signal: AbortSignal) =>
  request<Place>(`geocode/reverse?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}`, { signal })

export const planTrip = (trip: TripRequest, signal: AbortSignal) =>
  request<Trip>('trips', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(trip),
    signal,
  })

export const getTrip = (id: string, spacing: Spacing, signal?: AbortSignal) =>
  request<Trip>(`trips/${id}?spacing=${spacing}`, { signal })

export const getHeatmap = (id: string, signal: AbortSignal) =>
  request<Heatmap>(`trips/${id}/heatmap`, { signal })

export const getDepartures = (id: string, signal: AbortSignal) =>
  request<{ departures: DepartureHour[] }>(`trips/${id}/departures`, { signal }).then(
    (body) => body.departures,
  )
