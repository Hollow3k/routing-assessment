import type { Route, Trip } from '../lib/api'
import { clockTime, dayTime, duration, miles, routeName, timeRange, zoneName } from '../lib/format'
import { LEVEL_COLOR, LEVEL_LABEL } from '../lib/risk'

type Props = {
  trip: Trip
  route: Route
  index: number
  selected: boolean
  onSelect: () => void
}

/** The whole route as one bar, coloured mile by mile. */
export function RiskStrip({ route }: { route: Route }) {
  const parts: { level: Route['worst_level']; miles: number }[] = []
  route.checkpoints.forEach((point, i, all) => {
    const start = i ? (all[i - 1].mile + point.mile) / 2 : 0
    const end = i < all.length - 1 ? (point.mile + all[i + 1].mile) / 2 : route.distance_miles
    const last = parts.at(-1)
    if (last?.level === point.level) last.miles += end - start
    else parts.push({ level: point.level, miles: end - start })
  })
  const summary = parts.map((part) => `${miles(part.miles)} mi ${LEVEL_LABEL[part.level]}`).join(', ')
  return (
    <div className="strip" role="img" aria-label={`Risk along the route: ${summary}`}>
      {parts.map((part, i) => (
        <i
          key={i}
          title={`${LEVEL_LABEL[part.level]}, ${miles(part.miles)} mi`}
          style={{ flexGrow: part.miles, background: LEVEL_COLOR[part.level] }}
        />
      ))}
    </div>
  )
}

function RouteCard({ trip, route, index, selected, onSelect }: Props) {
  const origin = trip.origin.time_zone
  const destination = trip.destination.time_zone
  const recommended = route.id === trip.recommended_route_id
  const fastest = route.id === trip.fastest_route_id
  const sameDay =
    dayTime(trip.departure, origin).slice(0, 3) === dayTime(route.arrival, destination).slice(0, 3)
  const arrival = (sameDay ? clockTime : dayTime)(route.arrival, destination)

  return (
    <li className={`route ${selected ? 'is-selected' : ''}`}>
      <button type="button" className="route-main" aria-pressed={selected} onClick={onSelect}>
        <span className="route-top">
          <span className="route-letter">{routeName(index)}</span>
          <span className="route-tags">
            {recommended && <span className="tag tag-dark">Recommended</span>}
            {fastest && <span className="tag">Fastest</span>}
          </span>
          <span className="level" style={{ '--level': LEVEL_COLOR[route.worst_level] } as React.CSSProperties}>
            {LEVEL_LABEL[route.worst_level]}
          </span>
        </span>
        <span className="route-figures">
          <strong>{duration(route.duration_seconds)}</strong>
          <span>
            {miles(route.distance_miles)} mi
            {!fastest && route.extra_seconds >= 60 && <> · +{duration(route.extra_seconds)}</>}
            <br />
            Arrives {arrival} {zoneName(route.arrival, destination)}
          </span>
        </span>
        <RiskStrip route={route} />
      </button>
      {selected && (
        <div className="route-problems">
          {route.problems.length ? (
            <ul>
              {route.problems.slice(0, 6).map((problem, i) => (
                <li key={i} style={{ '--level': LEVEL_COLOR[problem.level] } as React.CSSProperties}>
                  {problem.reason}
                  <span>
                    Miles {miles(problem.miles[0])}–{miles(problem.miles[1])} ·{' '}
                    {timeRange(problem.eta[0], problem.eta[1], origin)}
                  </span>
                </li>
              ))}
              {route.problems.length > 6 && (
                <li className="route-more">And {route.problems.length - 6} smaller ones, listed under Checkpoints.</li>
              )}
            </ul>
          ) : route.status === 'incomplete' ? (
            <p>Some of this route’s weather is missing, so treat it as unchecked.</p>
          ) : (
            <p>No weather problems along the way.</p>
          )}
        </div>
      )}
    </li>
  )
}

export default RouteCard
