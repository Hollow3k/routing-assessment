import type { DepartureHour, Option, Spacing, Trip } from '../lib/api'
import { dayTime, duration, fullTime, routeName, shortPlace } from '../lib/format'
import { LEVEL_LABEL } from '../lib/risk'
import Checkpoints from './Checkpoints'
import DepartureStrip from './DepartureStrip'
import RouteCard from './RouteCard'

type Props = {
  trip: Trip
  departures: DepartureHour[] | null
  selectedId: string
  busy: boolean
  refilling: boolean
  error: string
  onSelect: (routeId: string) => void
  onSpacing: (spacing: Spacing) => void
  onPick: (index: number) => void
  onReplan: (departure: string) => void
  onBack: () => void
}

function Results({
  trip, departures, selectedId, busy, refilling, error, onSelect, onSpacing, onPick, onReplan, onBack,
}: Props) {
  const zone = trip.origin.time_zone
  const route = trip.routes.find((one) => one.id === selectedId) ?? trip.routes[0]
  const name = (id: string) => {
    const index = trip.routes.findIndex((one) => one.id === id)
    return index < 0 ? 'another route' : `route ${routeName(index)}`
  }
  const recommended = trip.routes.find((one) => one.id === trip.recommended_route_id)
  const headline = !recommended
    ? 'Don’t leave yet'
    : recommended.status === 'incomplete'
      ? 'Weather is incomplete'
      : `Take ${name(recommended.id)}`
  const mood = !recommended ? 'stop' : recommended.status === 'clear' ? 'calm' : 'care'

  return (
    <div className="results">
      <button type="button" className="trip-summary" onClick={onBack}>
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M16 10H4.5M9.5 5l-5 5 5 5" />
        </svg>
        <span className="visually-hidden">Back to trip details:</span>
        <span>
          <strong>
            {shortPlace(trip.origin.label)} to {shortPlace(trip.destination.label)}
          </strong>
          {fullTime(trip.departure, zone)} · {trip.load_weight_lb.toLocaleString('en-US')} lb
        </span>
      </button>

      <section className={`verdict verdict-${mood}`} aria-live="polite">
        <h2>{headline}</h2>
        <p>{trip.explanation}</p>
        {refilling && trip.retry_after_seconds && <p>Getting the rest. This updates by itself within about a minute.</p>}
        {!recommended && <NextSafe trip={trip} onReplan={onReplan} />}
      </section>

      {error && <p className="form-error" role="alert">{error}</p>}

      {recommended && <Alternative trip={trip} name={name} onReplan={onReplan} />}

      <ul className="routes">
        {trip.routes.map((one, i) => (
          <RouteCard
            key={one.id}
            trip={trip}
            route={one}
            index={i}
            selected={one.id === route.id}
            onSelect={() => onSelect(one.id)}
          />
        ))}
      </ul>

      {departures && <DepartureStrip key={trip.id} trip={trip} hours={departures} onReplan={onReplan} />}
      <Checkpoints trip={trip} route={route} busy={busy} onSpacing={onSpacing} onPick={onPick} />

      <div className="notes">
        {trip.warnings.map((warning) => (
          <p key={warning}>{warning}</p>
        ))}
        <p>
          Best of {trip.routes_checked} routes checked. Rest stops are not included, so allow extra time on
          long drives.
        </p>
      </div>
    </div>
  )
}

function NextSafe({ trip, onReplan }: { trip: Trip; onReplan: Props['onReplan'] }) {
  // A time the driver said would work comes first, unless it is Severe and a calmer one is near.
  const flexible = trip.best_option
  const soonest = trip.next_safe_departure
  const next = flexible && (flexible.worst_level !== 'severe' || !soonest) ? flexible : soonest
  if (!next) return <p>Nothing clears in the next 48 hours. Try a later date.</p>
  return (
    <button type="button" className="button button-light" onClick={() => onReplan(next.departure)}>
      Plan for {fullTime(next.departure, trip.origin.time_zone)} instead
    </button>
  )
}

/** Another departure worth considering: from the flexible window, or by waiting for the fastest road. */
function Alternative({ trip, name, onReplan }: { trip: Trip; name: (id: string) => string; onReplan: Props['onReplan'] }) {
  const zone = trip.origin.time_zone
  const best = trip.best_option
  const wait = trip.wait_for_fastest
  let option: Option
  let title: string
  let text: string

  if (best && best.shift_hours !== 0) {
    option = best
    title = `Better: leave ${fullTime(best.departure, zone)}`
    text = `Within your flexible times, ${name(best.route_id)} takes ${duration(best.duration_seconds)} with ${LEVEL_LABEL[best.worst_level]} risk.`
  } else if (wait) {
    option = wait
    title = `Or wait ${wait.shift_hours} h for the fastest route`
    text = wait.arrives_before_recommended
      ? `It is forecast to clear by ${dayTime(wait.departure, zone)}, and still gets you there sooner.`
      : `It is forecast to clear by ${dayTime(wait.departure, zone)}, but you would arrive later overall.`
  } else {
    return null
  }

  return (
    <div className="alternative">
      <div>
        <h3>{title}</h3>
        <p>{text}</p>
      </div>
      <button type="button" className="button button-secondary button-small" onClick={() => onReplan(option.departure)}>
        Plan it
      </button>
    </div>
  )
}

export default Results
