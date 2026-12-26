import { useState } from 'react'
import Segmented from './Segmented'

type Props = {
  label: string
  unit: 'day' | 'hour'
  max: number
  value: number
  onChange: (value: number) => void
}

type Choice = 'exact' | 'one' | 'custom'

const FIRST_CUSTOM = 2

/** How far from the chosen time the driver could leave: exact, ±1, or any amount up to `max`. */
function FlexInput({ label, unit, max, value, onChange }: Props) {
  const [custom, setCustom] = useState(value > 1)
  const choice: Choice = custom ? 'custom' : value ? 'one' : 'exact'
  const units = (count: number) => `${count} ${unit}${count === 1 ? '' : 's'}`

  return (
    <div className="flex-input">
      <Segmented<Choice>
        label={label}
        value={choice}
        onChange={(next) => {
          setCustom(next === 'custom')
          onChange(next === 'exact' ? 0 : next === 'one' ? 1 : FIRST_CUSTOM)
        }}
        options={[
          { value: 'exact', label: 'Exact' },
          { value: 'one', label: '±1' },
          { value: 'custom', label: 'Custom' },
        ]}
      />
      {custom && (
        <div className="stepper" role="group" aria-label={`Custom ${label.toLowerCase()}`}>
          <button
            type="button"
            aria-label={`One ${unit} less`}
            disabled={value <= 1}
            onClick={() => onChange(value - 1)}
          >
            −
          </button>
          <output aria-live="polite">±{units(value)}</output>
          <button
            type="button"
            aria-label={`One ${unit} more`}
            disabled={value >= max}
            onClick={() => onChange(value + 1)}
          >
            +
          </button>
        </div>
      )}
    </div>
  )
}

export default FlexInput
