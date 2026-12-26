import { useId } from 'react'

type Props<T extends string | number> = {
  label: string
  /** Hides the label visually when the choices explain themselves. */
  quiet?: boolean
  options: { value: T; label: string }[]
  value: T
  onChange: (value: T) => void
  disabled?: boolean
}

function Segmented<T extends string | number>({
  label, quiet, options, value, onChange, disabled,
}: Props<T>) {
  const name = useId()
  return (
    <fieldset className="segmented" disabled={disabled}>
      <legend className={quiet ? 'visually-hidden' : ''}>{label}</legend>
      <div>
        {options.map((option) => (
          <label key={option.value}>
            <input
              type="radio"
              name={name}
              checked={option.value === value}
              onChange={() => onChange(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

export default Segmented
