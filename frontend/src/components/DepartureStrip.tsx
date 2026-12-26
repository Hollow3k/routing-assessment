import { useState } from 'react'
import type { DepartureHour, LevelKey, Trip } from '../lib/api'
import { dayTime } from '../lib/format'
import { LEVEL_COLOR, LEVEL_LABEL } from '../lib/risk'

const HEIGHT: Record<LevelKey, number> = {
  low: 22, moderate: 42, high: 62, severe: 82, no_travel: 100, unknown: 22,
}

type Props = { trip: Trip; hours: DepartureHour[]; onReplan: (departure: string) => void }

/** The best achievable result for each hour the driver could leave. */
function DepartureStrip({ trip, hours, onReplan }: Props) {
  const [picked, setPicked] = useState(0)
  const zone = trip.origin.time_zone
  const hour = hours[picked]
  const calm = hours.every((one) => one.worst_level === 'low')

  return (
    <details className="section" open>
      <summary>Best time to leave</summary>
      <div className="section-body">
        <div className="departures-readout">
          <strong>{dayTime(hour.departure, zone)}</strong>
          <span className="level" style={{ '--level': LEVEL_COLOR[hour.worst_level] } as React.CSSProperties}>
            {LEVEL_LABEL[hour.worst_level]}
          </span>
        </div>
        <div className={`departures ${calm ? 'is-calm' : ''}`}>
          <div className="departures-bars" aria-hidden="true">
            {hours.map((one, i) => (
              <i
                key={one.shift_hours}
                className={i === picked ? 'is-picked' : ''}
                style={{ height: calm ? '100%' : `${HEIGHT[one.worst_level]}%`, background: LEVEL_COLOR[one.worst_level] }}
              />
            ))}
          </div>
          <input
            type="range"
            min={0}
            max={hours.length - 1}
            value={picked}
            aria-label="Departure time"
            aria-valuetext={`${dayTime(hour.departure, zone)}, ${LEVEL_LABEL[hour.worst_level]} risk`}
            onChange={(event) => setPicked(Number(event.target.value))}
          />
        </div>
        <div className="departures-foot">
          <p>
            {calm
              ? 'Every hour in the next two days has a route with Low risk.'
              : 'Worst weather on the best route, for each hour over the next two days.'}
          </p>
          {picked > 0 && (
            <button type="button" className="button button-secondary button-small" onClick={() => onReplan(hour.departure)}>
              Plan this time
            </button>
          )}
        </div>
      </div>
    </details>
  )
}

export default DepartureStrip
