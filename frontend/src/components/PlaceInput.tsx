import { type KeyboardEvent, useEffect, useId, useState } from 'react'
import { type Place, searchPlaces } from '../lib/api'

type Props = {
  label: string
  placeholder: string
  value: Place | null
  onChange: (place: Place | null) => void
  error?: string
  /** Waiting for a click on the map for this place. */
  picking: boolean
  /** Looking up the name of the clicked point. */
  locating: boolean
  onPickOnMap: () => void
}

function PlaceInput({ label, placeholder, value, onChange, error, picking, locating, onPickOnMap }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [picked, setPicked] = useState(value)
  const [places, setPlaces] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [note, setNote] = useState('')

  // The value can also change from outside, through the example trips.
  if (value !== picked) {
    setPicked(value)
    if (value) setText(value.label)
  }

  const query = value ? '' : text.trim()
  useEffect(() => {
    if (query.length < 2) return
    const request = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const found = await searchPlaces(query, request.signal)
        setPlaces(found)
        setActive(0)
        setNote(found.length ? '' : 'No places found')
      } catch {
        if (request.signal.aborted) return
        setPlaces([])
        setNote('Place search is not responding')
      }
    }, 250)
    return () => {
      clearTimeout(timer)
      request.abort()
    }
  }, [query])

  const visible = open && query.length >= 2 && (places.length > 0 || note !== '')

  const pick = (place: Place) => {
    onChange(place)
    setPlaces([])
    setOpen(false)
  }

  const onKeyDown = (event: KeyboardEvent) => {
    if (!visible || !places.length) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive((active + step + places.length) % places.length)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      pick(places[active])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        aria-expanded={visible}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={visible && places.length ? `${id}-${active}` : undefined}
        aria-invalid={!!error}
        aria-describedby={error ? `${id}-error` : undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={locating ? 'Finding the address…' : text}
        readOnly={locating}
        onChange={(event) => {
          setText(event.target.value)
          setPlaces([])
          setNote('')
          setOpen(true)
          if (value) onChange(null)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      <button
        type="button"
        className="place-map"
        aria-label={`${label}: choose on the map`}
        title="Choose on the map"
        aria-pressed={picking}
        onClick={onPickOnMap}
      >
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M10 17.5s5.5-5 5.5-9.2a5.5 5.5 0 0 0-11 0c0 4.2 5.5 9.2 5.5 9.2Z" />
          <circle cx="10" cy="8.2" r="1.9" />
        </svg>
      </button>
      {visible && (
        <ul id={`${id}-list`} role="listbox" aria-label={label} className="place-list">
          {places.map((place, i) => {
            const [name, ...rest] = place.label.split(', ')
            return (
              <li
                key={place.label}
                id={`${id}-${i}`}
                role="option"
                aria-selected={i === active}
                onPointerDown={(event) => event.preventDefault()} // keeps focus in the input
                onClick={() => pick(place)}
                onPointerMove={() => setActive(i)}
              >
                {name} <span>{rest.join(', ')}</span>
              </li>
            )
          })}
          {!places.length && <li className="place-note">{note}</li>}
        </ul>
      )}
      {error && <p id={`${id}-error`} className="field-error">{error}</p>}
    </div>
  )
}

export default PlaceInput
