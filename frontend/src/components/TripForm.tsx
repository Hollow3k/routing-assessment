import { type FormEvent, useState } from 'react'
import type { Place, TripRequest } from '../lib/api'
import { forecastWindow } from '../lib/forecastWindow'
import { shortPlace, wallClock, wallDay } from '../lib/format'
import DepartureInput from './DepartureInput'
import FlexInput from './FlexInput'
import PlaceInput from './PlaceInput'

export type FormValues = Omit<TripRequest, 'origin' | 'destination'> & {
  origin: Place | null
  destination: Place | null
}

export type PlaceField = 'origin' | 'destination'

const MAX_LOAD = 45_000

const CITIES = {
  dallas: { label: 'Dallas, Texas, United States', lat: 32.7767, lon: -96.797, time_zone: 'America/Chicago' },
  houston: { label: 'Houston, Texas, United States', lat: 29.7604, lon: -95.3698, time_zone: 'America/Chicago' },
  chicago: { label: 'Chicago, Illinois, United States', lat: 41.8781, lon: -87.6298, time_zone: 'America/Chicago' },
  denver: { label: 'Denver, Colorado, United States', lat: 39.7392, lon: -104.9903, time_zone: 'America/Denver' },
  seattle: { label: 'Seattle, Washington, United States', lat: 47.6062, lon: -122.3321, time_zone: 'America/Los_Angeles' },
  boise: { label: 'Boise, Idaho, United States', lat: 43.615, lon: -116.2023, time_zone: 'America/Boise' },
}

const EXAMPLES: [Place, Place][] = [
  [CITIES.dallas, CITIES.houston],
  [CITIES.seattle, CITIES.boise],
  [CITIES.chicago, CITIES.denver],
]

function loadHint(load: number) {
  if (load > 40_000) return 'Winds from 35 mph count as Severe, and from 45 mph as No travel.'
  if (load > 30_000) return 'Winds from 45 mph count as No travel.'
  return 'Standard wind limits apply. Heavier loads have stricter ones.'
}

type Props = {
  values: FormValues
  onChange: (change: Partial<FormValues>) => void
  /** The place being chosen on the map, and the one whose address is being looked up. */
  picking: PlaceField | null
  locating: PlaceField | null
  onPickOnMap: (field: PlaceField) => void
  error: { message: string; fields: Record<string, unknown> } | null
  onSubmit: (trip: TripRequest) => void
}

function TripForm({
  values, onChange: set, picking, locating, onPickOnMap, error, onSubmit,
}: Props) {
  const [submitted, setSubmitted] = useState(false)

  const [now] = useState(Date.now)
  const { min, max } = forecastWindow(values.origin, values.destination, now)
  const { departure } = values
  const departureError =
    departure < min
      ? 'That time has passed where the trip starts. Choose a later one.'
      : departure > max
        ? `The forecast does not reach that far for this trip. Leave by ${wallDay(max)}, ${wallClock(max)}.`
        : ''

  const load = values.load_weight_lb
  const loadError = load < 1 || load > MAX_LOAD ? `Enter 1 to ${MAX_LOAD.toLocaleString('en-US')} lb.` : ''

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setSubmitted(true)
    const { origin, destination } = values
    if (origin && destination && !locating && !departureError && !loadError) {
      onSubmit({ ...values, origin, destination })
    }
  }

  return (
    <form className="form" onSubmit={submit} noValidate>
      <div className="form-places">
        <PlaceInput
          label="From"
          placeholder="City or address"
          value={values.origin}
          onChange={(origin) => set({ origin })}
          picking={picking === 'origin'}
          locating={locating === 'origin'}
          onPickOnMap={() => onPickOnMap('origin')}
          error={submitted && !values.origin ? 'Choose a place from the list or the map.' : undefined}
        />
        <PlaceInput
          label="To"
          placeholder="City or address"
          value={values.destination}
          onChange={(destination) => set({ destination })}
          picking={picking === 'destination'}
          locating={locating === 'destination'}
          onPickOnMap={() => onPickOnMap('destination')}
          error={submitted && !values.destination ? 'Choose a place from the list or the map.' : undefined}
        />
      </div>

      {!values.origin && !values.destination && (
        <div className="examples">
          <span>Try</span>
          {EXAMPLES.map(([origin, destination]) => (
            <button key={origin.label} type="button" onClick={() => set({ origin, destination })}>
              {shortPlace(origin.label)} to {shortPlace(destination.label)}
            </button>
          ))}
        </div>
      )}

      <DepartureInput
        value={values.departure}
        min={min}
        max={max}
        onChange={(departure) => set({ departure })}
        hint={`Local time where the trip starts. Forecasts cover departures through ${wallDay(max)}.`}
        error={departureError}
      />

      <div className="form-row">
        <FlexInput
          label="Flexible days"
          unit="day"
          max={7}
          value={values.flex_days}
          onChange={(flex_days) => set({ flex_days })}
        />
        <FlexInput
          label="Flexible hours"
          unit="hour"
          max={12}
          value={values.flex_hours}
          onChange={(flex_hours) => set({ flex_hours })}
        />
      </div>

      <div className="field load">
        <label htmlFor="load">Load weight</label>
        <div className="load-value">
          <input
            id="load"
            type="text"
            inputMode="numeric"
            value={load ? load.toLocaleString('en-US') : ''}
            onChange={(event) =>
              set({ load_weight_lb: Number(event.target.value.replace(/\D/g, '').slice(0, 6)) })
            }
            aria-describedby="load-hint"
            aria-invalid={submitted && !!loadError}
          />
          <span>lb</span>
        </div>
        <input
          type="range"
          className="range"
          min={0}
          max={MAX_LOAD}
          step={500}
          value={load}
          aria-label="Load weight in pounds"
          onChange={(event) => set({ load_weight_lb: Number(event.target.value) })}
          style={{ '--fill': `${Math.min(100, (load / MAX_LOAD) * 100)}%` } as React.CSSProperties}
        />
        <p id="load-hint" className={submitted && loadError ? 'field-error' : 'field-hint'}>
          {submitted && loadError ? loadError : loadHint(load)}
        </p>
      </div>

      {error && <p className="form-error" role="alert">{error.message}</p>}

      <div className="form-actions">
        <button className="button button-primary">Find the safest route</button>
      </div>
    </form>
  )
}

export default TripForm
