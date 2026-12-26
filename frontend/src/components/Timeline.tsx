import { useEffect, useMemo, useState } from 'react'
import type { Route, Trip } from '../lib/api'
import { clock, useClock } from '../lib/clock'
import { dayTime, HOUR_MS, miles, zoneName } from '../lib/format'
import { type HeatLayer, LEVEL_COLOR, LEVEL_LABEL, LEVELS } from '../lib/risk'
import { truckPath } from '../map/truckPath'
import Segmented from './Segmented'

const LAST_HOUR = 48
const PLAY_SECONDS = 8
const MAX_HOURS_PER_SECOND = 4

const LAYERS: { value: HeatLayer; label: string }[] = [
  { value: 'risk', label: 'Risk' },
  { value: 'wind', label: 'Wind' },
  { value: 'rain', label: 'Rain' },
  { value: 'snow', label: 'Snow' },
]

type Props = {
  trip: Trip
  route: Route
  layer: HeatLayer
  onLayer: (layer: HeatLayer) => void
  state: 'loading' | 'ready' | 'failed'
  /** The chosen layer is zero everywhere, all the time. */
  empty: boolean
  missing: 'none' | 'some' | 'all'
  /** Missing forecasts will be asked for again shortly. */
  refilling: boolean
}

function Timeline({ trip, route, layer, onLayer, state, empty, missing, refilling }: Props) {
  const hour = useClock()
  const [playing, setPlaying] = useState(false)
  const zone = trip.origin.time_zone
  const time = Date.parse(trip.departure) + hour * HOUR_MS
  const at = useMemo(() => truckPath(route, trip.departure), [route, trip.departure])
  const truck = at(hour)
  // Playback covers the drive only. The slider still reaches the full 48 hours.
  const arrival = (Date.parse(route.checkpoints.at(-1)!.eta) - Date.parse(trip.departure)) / HOUR_MS
  const playEnd = Math.min(arrival, LAST_HOUR)

  useEffect(() => {
    if (!playing) return
    let frame = 0
    let previous = performance.now()
    const speed = Math.min(playEnd / PLAY_SECONDS, MAX_HOURS_PER_SECOND)
    const step = (now: number) => {
      const next = clock.get() + ((now - previous) / 1000) * speed
      previous = now
      clock.set(Math.min(next, playEnd))
      if (next >= playEnd) setPlaying(false)
      else frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [playing, playEnd])

  // The part of the track the drive takes up, coloured by the risk met at each hour.
  const track = useMemo(() => {
    const start = Date.parse(trip.departure)
    const percent = (hours: number) => `${Math.min(100, (hours / LAST_HOUR) * 100).toFixed(2)}%`
    const hours = route.checkpoints.map((point) => (Date.parse(point.eta) - start) / HOUR_MS)
    const stops = route.checkpoints.map((point, i) => {
      const from = i ? (hours[i - 1] + hours[i]) / 2 : 0
      const to = i < hours.length - 1 ? (hours[i] + hours[i + 1]) / 2 : hours[i]
      return `${LEVEL_COLOR[point.level]} ${percent(from)} ${percent(to)}`
    })
    return `linear-gradient(90deg, ${stops.join(', ')}, #dcdce0 ${percent(hours.at(-1)!)} 100%)`
  }, [route, trip.departure])

  const toggle = () => {
    if (!playing && clock.get() >= playEnd) clock.set(0)
    setPlaying(!playing)
  }

  let note = ''
  if (state === 'loading') note = 'Loading the forecast…'
  else if (state === 'failed') note = 'The forecast map did not load. Route results are not affected.'
  else if (missing !== 'none' && refilling) note = 'Waiting for more forecast data. The map fills in within about a minute.'
  else if (missing === 'all') note = 'No forecast data for this area right now, so risk is unknown.'
  else if (empty && missing === 'some') note = `No ${layer} in the forecast we have, but some of it is missing.`
  else if (empty) note = `No ${layer} forecast around these routes for 48 hours`

  return (
    <section className="timeline" aria-label="Forecast timeline">
      <div className="timeline-head">
        <p className="timeline-time">
          <strong>{dayTime(time, zone)}</strong> {zoneName(time, zone)}
          <span>
            {hour === 0
              ? 'At departure'
              : truck.arrived
                ? 'Truck has arrived'
                : `Truck near mile ${miles(truck.mile)}`}
          </span>
        </p>
        <Segmented label="Weather layer" quiet value={layer} onChange={onLayer} options={LAYERS} />
      </div>

      <div className="timeline-controls">
        <button
          type="button"
          className="play"
          aria-label={playing ? 'Pause' : 'Play the drive'}
          onClick={toggle}
        >
          <svg viewBox="0 0 16 16" aria-hidden="true">
            {playing ? <path d="M4 3h3v10H4zM9 3h3v10H9z" /> : <path d="M5 2.8v10.4L13.2 8z" />}
          </svg>
        </button>
        <div className="scrub">
          <input
            type="range"
            min={0}
            max={LAST_HOUR}
            step={0.25}
            value={hour}
            aria-label="Hours after departure"
            aria-valuetext={`${Math.round(hour)} hours after departure, ${dayTime(time, zone)}`}
            onPointerDown={() => setPlaying(false)}
            onChange={(event) => {
              setPlaying(false)
              clock.set(Number(event.target.value))
            }}
            style={{ '--track': track } as React.CSSProperties}
          />
          <div className="scrub-ticks" aria-hidden="true">
            {[0, 12, 24, 36, 48].map((tick) => (
              <span key={tick}>{tick ? `+${tick} h` : 'Leave'}</span>
            ))}
          </div>
        </div>
      </div>

      <div className="timeline-foot">
        {note ? (
          <p>{note}</p>
        ) : (
          <ul className="legend" aria-label="Risk colours">
            {LEVELS.map((level) => (
              <li key={level}>
                <i style={{ background: LEVEL_COLOR[level] }} />
                {LEVEL_LABEL[level]}
              </li>
            ))}
            {missing === 'some' && <li>Blank: no data</li>}
          </ul>
        )}
      </div>
    </section>
  )
}

export default Timeline
