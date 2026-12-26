import { useId, useState } from 'react'
import { wallClock, wallDate, wallDay, wallMonth } from '../lib/format'

const DAY_MS = 86_400_000
const STEP = 15
const LAST_SLOT = 24 * 60 - STEP
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

type Props = {
  /** All times are wall-clock times at the origin, like 2027-01-05T08:00. */
  value: string
  min: string
  max: string
  onChange: (value: string) => void
  hint: string
  error?: string
}

const toMinutes = (wall: string) => Number(wall.slice(11, 13)) * 60 + Number(wall.slice(14, 16))

const join = (day: string, minutes: number) =>
  `${day}T${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`

function daysBetween(first: string, last: string) {
  const days: string[] = []
  for (let time = Date.parse(first); time <= Date.parse(last); time += DAY_MS) {
    days.push(new Date(time).toISOString().slice(0, 10))
  }
  return days
}

/** Date and time in one place, offering only departures the forecast covers. */
function DepartureInput({ value, min, max, onChange, hint, error }: Props) {
  const id = useId()
  const [open, setOpen] = useState(false)

  const day = value.slice(0, 10)
  const minutes = toMinutes(value)
  // The time last asked for, so passing through a shorter day does not lose it.
  const [wanted, setWanted] = useState(minutes)
  const firstDay = min.slice(0, 10)
  const lastDay = max.slice(0, 10)
  const days = daysBetween(firstDay, lastDay)
  const earliest = (on: string) => (on === firstDay ? toMinutes(min) : 0)
  const latest = (on: string) => (on === lastDay ? toMinutes(max) : LAST_SLOT)

  const pick = (nextDay: string, nextMinutes: number) =>
    onChange(join(nextDay, Math.min(latest(nextDay), Math.max(earliest(nextDay), nextMinutes))))

  const setTime = (next: number) => {
    setWanted(next)
    pick(day, next)
  }

  const from = earliest(day)
  const to = latest(day)
  const fill = to > from ? ((minutes - from) / (to - from)) * 100 : 100

  return (
    <div className="field when">
      <span id={`${id}-label`} className="field-label">Leave at</span>
      <button
        type="button"
        className="when-toggle"
        aria-expanded={open}
        aria-controls={`${id}-picker`}
        aria-labelledby={`${id}-label ${id}-value`}
        aria-describedby={`${id}-hint`}
        aria-invalid={!!error}
        onClick={() => setOpen(!open)}
      >
        <span id={`${id}-value`}>
          {wallDay(value)} <b>{wallClock(value)}</b>
        </span>
      </button>

      {open && (
        <div id={`${id}-picker`} className="when-picker">
          <fieldset className="when-days">
            <legend className="visually-hidden">Departure day</legend>
            {WEEKDAYS.map((name) => (
              <span key={name} className="when-weekday" aria-hidden="true">{name}</span>
            ))}
            {days.map((one, i) => (
              <label
                key={one}
                style={i ? undefined : { gridColumnStart: new Date(one).getUTCDay() + 1 }}
              >
                <input
                  type="radio"
                  name={`${id}-day`}
                  aria-label={wallDay(one)}
                  checked={one === day}
                  onChange={() => pick(one, wanted)}
                />
                <span>
                  {wallDate(one)}
                  {(i === 0 || one.endsWith('-01')) && <small>{wallMonth(one)}</small>}
                </span>
              </label>
            ))}
          </fieldset>

          <div className="stepper when-time">
            <button
              type="button"
              aria-label="15 minutes earlier"
              disabled={minutes <= from}
              onClick={() => setTime(minutes - STEP)}
            >
              −
            </button>
            <output>{wallClock(value)}</output>
            <button
              type="button"
              aria-label="15 minutes later"
              disabled={minutes >= to}
              onClick={() => setTime(minutes + STEP)}
            >
              +
            </button>
          </div>
          <input
            type="range"
            className="range"
            min={from}
            max={to}
            step={STEP}
            value={minutes}
            aria-label="Departure time"
            aria-valuetext={wallClock(value)}
            onChange={(event) => setTime(Number(event.target.value))}
            style={{ '--fill': `${fill}%` } as React.CSSProperties}
          />
          <div className="when-ends" aria-hidden="true">
            <span>{wallClock(join(day, from))}</span>
            <span>{wallClock(join(day, to))}</span>
          </div>
        </div>
      )}

      <p id={`${id}-hint`} className={error ? 'field-error' : 'field-hint'}>{error || hint}</p>
    </div>
  )
}

export default DepartureInput
