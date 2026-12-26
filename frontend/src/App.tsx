import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Loading from './components/Loading'
import Logo from './components/Logo'
import Results from './components/Results'
import Timeline from './components/Timeline'
import TripForm, { type FormValues, type PlaceField } from './components/TripForm'
import {
  ApiError,
  type DepartureHour,
  getDepartures,
  getHeatmap,
  getTrip,
  placeAt,
  type Heatmap,
  planTrip,
  type Spacing,
  type Trip,
  type TripRequest,
} from './lib/api'
import { clock } from './lib/clock'
import { wallTime, shortPlace } from './lib/format'
import type { HeatLayer } from './lib/risk'
import { isSmallScreen } from './lib/screen'
import { HeatField } from './map/heatField'
import MapView from './map/MapView'

function defaults(): FormValues {
  const tomorrow = new Date()
  tomorrow.setDate(tomorrow.getDate() + 1)
  const two = (value: number) => String(value).padStart(2, '0')
  return {
    origin: null,
    destination: null,
    departure: `${tomorrow.getFullYear()}-${two(tomorrow.getMonth() + 1)}-${two(tomorrow.getDate())}T08:00`,
    load_weight_lb: 42_000,
    spacing_miles: 25,
    flex_days: 0,
    flex_hours: 0,
  }
}

/** Tries at filling in missing weather, so an outage does not mean asking forever. */
const MAX_REFILLS = 5

type FormError = { message: string; fields: Record<string, unknown> }

const toError = (error: unknown): FormError =>
  error instanceof ApiError
    ? { message: error.message, fields: error.fields }
    : { message: 'Something went wrong. Please try again.', fields: {} }

function App() {
  const [values, setValues] = useState<FormValues>(defaults)
  const [trip, setTrip] = useState<Trip | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [view, setView] = useState<'form' | 'loading' | 'results'>('form')
  const [error, setError] = useState<FormError | null>(null)
  const [busy, setBusy] = useState(false)
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null)
  const [heatFailed, setHeatFailed] = useState(false)
  const [departures, setDepartures] = useState<DepartureHour[] | null>(null)
  const [layer, setLayer] = useState<HeatLayer>('risk')
  const [focus, setFocus] = useState<{ index: number } | null>(null)
  const [picking, setPicking] = useState<PlaceField | null>(null)
  const [locating, setLocating] = useState<PlaceField | null>(null)
  const lookup = useRef<AbortController | null>(null)
  const planning = useRef<AbortController | null>(null)
  const panel = useRef<HTMLElement>(null)
  const refills = useRef(0)
  const [refillsLeft, setRefillsLeft] = useState(true)

  const plan = async (request: TripRequest) => {
    planning.current?.abort()
    const controller = new AbortController()
    planning.current = controller
    setView('loading')
    setError(null)
    try {
      const planned = await planTrip(request, controller.signal)
      if (controller.signal.aborted) return
      clock.set(0)
      if (planned.id !== trip?.id) {
        setHeatmap(null)
        setHeatFailed(false)
        setDepartures(null)
        refills.current = 0
        setRefillsLeft(true)
      }
      setTrip(planned)
      setSelectedId(planned.recommended_route_id ?? planned.fastest_route_id)
      setValues({
        ...request,
        departure: wallTime(planned.departure, planned.origin.time_zone),
      })
      setFocus(null)
      setView('results')
      panel.current?.scrollTo({ top: 0 })
      window.scrollTo({ top: 0 })
    } catch (problem) {
      if (controller.signal.aborted) return
      setValues(request)
      setError(toError(problem))
      setView('form')
    }
  }

  const stopPicking = () => {
    lookup.current?.abort()
    setPicking(null)
    setLocating(null)
  }

  const startPicking = (field: PlaceField) => {
    const again = picking === field
    stopPicking()
    if (again) return
    setPicking(field)
    if (isSmallScreen()) window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const pickPoint = async (lat: number, lon: number) => {
    if (!picking) return
    const field = picking
    stopPicking()
    const controller = new AbortController()
    lookup.current = controller
    setLocating(field)
    setError(null)
    try {
      const place = await placeAt(lat, lon, controller.signal)
      if (controller.signal.aborted) return
      setValues((old) => ({ ...old, [field]: place }))
    } catch (problem) {
      if (controller.signal.aborted) return
      setError(toError(problem))
    }
    setLocating(null)
  }

  useEffect(() => {
    if (!picking) return
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && setPicking(null)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [picking])

  const replan = (departure: string) => {
    if (!trip) return
    const { origin, destination, load_weight_lb } = trip
    const place = ({ label, lat, lon, time_zone }: Trip['origin']) => ({ label, lat, lon, time_zone })
    void plan({
      origin: place(origin),
      destination: place(destination),
      load_weight_lb,
      departure,
      spacing_miles: trip.spacing_miles,
      flex_days: 0,
      flex_hours: 0,
    })
  }

  const changeSpacing = async (spacing: Spacing) => {
    if (!trip) return
    setBusy(true)
    setError(null)
    try {
      const updated = await getTrip(trip.id, spacing)
      setTrip(updated)
      setValues((old) => ({ ...old, spacing_miles: spacing }))
      setFocus(null)
      if (!updated.routes.some((route) => route.id === selectedId)) {
        setSelectedId(updated.recommended_route_id ?? updated.fastest_route_id)
      }
    } catch (problem) {
      setError(toError(problem))
    } finally {
      setBusy(false)
    }
  }

  // The heatmap and departure times arrive after the answer, so they never delay it.
  const tripId = trip?.id
  useEffect(() => {
    if (!tripId) return
    const controller = new AbortController()
    const { signal } = controller
    getHeatmap(tripId, signal).then(setHeatmap, () => signal.aborted || setHeatFailed(true))
    getDepartures(tripId, signal).then(setDepartures, () => {}) // optional extra
    return () => controller.abort()
  }, [tripId])

  // Free weather has a per-minute limit. When it cuts a trip short, fill in the rest once it
  // resets: the routes first, because they decide the answer.
  const waiting = refillsLeft && (trip?.retry_after_seconds || heatmap?.retry_after_seconds)
  useEffect(() => {
    if (!trip || !waiting) return
    const controller = new AbortController()
    const { signal } = controller
    const refill = async () => {
      refills.current += 1
      try {
        const updated = trip.retry_after_seconds ? await getTrip(trip.id, trip.spacing_miles, signal) : trip
        const heat = await getHeatmap(trip.id, signal)
        const hours = await getDepartures(trip.id, signal)
        if (signal.aborted) return
        // Follow a new recommendation only if the driver was looking at the old one.
        setSelectedId((id) => {
          const kept = updated.routes.some((route) => route.id === id)
          const best = updated.recommended_route_id ?? updated.fastest_route_id
          return kept && id !== (trip.recommended_route_id ?? trip.fastest_route_id) ? id : best
        })
        setTrip(updated)
        setHeatmap(heat)
        setHeatFailed(false)
        setDepartures(hours)
        if (refills.current >= MAX_REFILLS) setRefillsLeft(false)
      } catch {
        if (!signal.aborted) setRefillsLeft(false)
      }
    }
    const timer = setTimeout(refill, waiting * 1000)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [trip, heatmap, waiting])

  const field = useMemo(() => (heatmap?.cells.length ? new HeatField(heatmap) : null), [heatmap])
  const select = useCallback((id: string) => {
    setSelectedId(id)
    setFocus(null)
  }, [])
  const ends = view === 'results' && trip ? trip : values
  const route = trip?.routes.find((one) => one.id === selectedId) ?? trip?.routes[0]

  return (
    <main className={`app ${trip ? 'has-trip' : ''}`}>
      <div className={`stage ${picking ? 'is-picking' : ''}`}>
        <MapView
          trip={trip}
          field={field}
          layer={layer}
          selectedId={selectedId}
          onSelect={select}
          focus={focus}
          origin={ends.origin}
          destination={ends.destination}
          onPick={picking ? pickPoint : null}
        />
        {picking && (
          <div className="pick-banner" role="status">
            Click the map where the trip {picking === 'origin' ? 'starts' : 'ends'}
            <button type="button" onClick={stopPicking}>Cancel</button>
          </div>
        )}
        {trip && route && (
          <Timeline
            key={trip.id}
            trip={trip}
            route={route}
            layer={layer}
            onLayer={setLayer}
            state={field ? 'ready' : heatFailed ? 'failed' : 'loading'}
            empty={!!field && field.peak[layer] === 0}
            missing={field?.missing ?? 'none'}
            refilling={!!waiting}
          />
        )}
      </div>

      <section className="panel" ref={panel} aria-label="Trip planner">
        <header className="brand">
          <Logo />
        </header>
        {view === 'form' && (
          <>
            <h1>Find the safest road through the weather.</h1>
            <TripForm
              values={values}
              onChange={(change) => {
                // Typing or choosing a place replaces whatever the map was being asked for.
                if ('origin' in change || 'destination' in change) stopPicking()
                setValues((old) => ({ ...old, ...change }))
              }}
              picking={picking}
              locating={locating}
              onPickOnMap={startPicking}
              error={error}
              onSubmit={(request) => {
                stopPicking()
                setValues(request)
                void plan(request)
              }}
            />
          </>
        )}
        {view === 'loading' && (
          <Loading
            text={
              values.origin && values.destination
                ? `${shortPlace(values.origin.label)} to ${shortPlace(values.destination.label)}`
                : 'Planning'
            }
          />
        )}
        {view === 'results' && trip && route && (
          <Results
            trip={trip}
            departures={departures}
            selectedId={route.id}
            busy={busy}
            refilling={!!waiting}
            error={error?.message ?? ''}
            onSelect={select}
            onSpacing={changeSpacing}
            onPick={(index) => {
              setFocus({ index })
              if (isSmallScreen()) window.scrollTo({ top: 0, behavior: 'smooth' })
            }}
            onReplan={replan}
            onBack={() => {
              setError(null)
              setView('form')
            }}
          />
        )}
      </section>
    </main>
  )
}

export default App
