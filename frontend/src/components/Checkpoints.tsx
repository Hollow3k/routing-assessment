import type { Route, Spacing, Trip } from '../lib/api'
import { dayTime, miles, zoneName } from '../lib/format'
import { LEVEL_COLOR, LEVEL_LABEL } from '../lib/risk'
import Segmented from './Segmented'

type Props = {
  trip: Trip
  route: Route
  busy: boolean
  onSpacing: (spacing: Spacing) => void
  onPick: (index: number) => void
}

const value = (number: number | null) => (number === null ? '–' : number)

function Checkpoints({ trip, route, busy, onSpacing, onPick }: Props) {
  const zone = trip.origin.time_zone
  return (
    <details className="section">
      <summary>
        Checkpoints <span>{route.checkpoints.length}</span>
      </summary>
      <div className="section-body">
        <Segmented
          label="Check the weather every"
          value={trip.spacing_miles}
          disabled={busy}
          onChange={onSpacing}
          options={[
            { value: 10, label: '10 mi' },
            { value: 25, label: '25 mi' },
            { value: 50, label: '50 mi' },
          ]}
        />
        <div className={`table-scroll ${busy ? 'is-busy' : ''}`}>
          <table>
            <thead>
              <tr>
                <th scope="col">Mile</th>
                <th scope="col">Time ({zoneName(trip.departure, zone)})</th>
                <th scope="col">Wind<small>mph</small></th>
                <th scope="col">Rain<small>in/hr</small></th>
                <th scope="col">Snow<small>in/hr</small></th>
              </tr>
            </thead>
            <tbody>
              {route.checkpoints.map((point, i) => (
                <tr key={point.mile} onClick={() => onPick(i)}>
                  <th scope="row">
                    <button
                      type="button"
                      aria-label={`Show mile ${miles(point.mile)} on the map, ${LEVEL_LABEL[point.level]} risk`}
                      title={LEVEL_LABEL[point.level]}
                    >
                      <i style={{ background: LEVEL_COLOR[point.level] }} />
                      {miles(point.mile)}
                    </button>
                  </th>
                  <td>{dayTime(point.eta, zone)}</td>
                  <td>{value(point.wind)}</td>
                  <td>{value(point.rain)}</td>
                  <td>{value(point.snow)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </details>
  )
}

export default Checkpoints
