import { useId, useState, useRef, useEffect } from 'react'
import type { InputHTMLAttributes } from 'react'

export interface NumericFieldProps {
  label?: string; value: number | null; onChange: (value: number | null) => void
  placeholder?: string; error?: boolean; required?: boolean; min?: number; max?: number
}
interface Props extends NumericFieldProps, Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'type' | 'max' | 'min'> {
  parse: (text: string) => number | null; format: (value: number) => string
}
export function NumericField({ label, value, onChange, placeholder, error, required, min, max, parse, format, ...rest }: Props) {
  const id = useId()
  const input = useRef<HTMLInputElement>(null)
  const [draft, setDraft] = useState<string | null>(null)
  const [touched, setTouched] = useState(false)
  const display = draft ?? (value === null ? '' : format(value))
  const number = (text: string) => {
    const n = parse(text)
    return n === null || (min !== undefined && n < min) || (max !== undefined && n > max) ? null : n
  }
  const invalid = Boolean(error || (display.trim() ? number(display) === null : required))
  const message = !display.trim() && required ? 'Kolom ini wajib diisi.' : 'Nilai tidak valid untuk kolom ini.'
  useEffect(() => { input.current?.setCustomValidity(invalid ? message : '') }, [invalid, message])
  return <div className="flex flex-col gap-gutter-xs">
    <label htmlFor={id} className="font-label text-label-md">{label}{required && <span aria-hidden="true"> *</span>}</label>
    <input id={id} ref={input} type="text" inputMode="numeric" required={required} value={display} placeholder={placeholder} {...rest}
      onChange={e => {const raw=e.currentTarget.value; setTouched(true); setDraft(raw); onChange(number(raw))}}
      onBlur={() => {setTouched(true); if (!display.trim() || number(display) !== null) setDraft(null)}}
      aria-invalid={(touched || !!error) && invalid} aria-describedby={touched && invalid ? `${id}-error` : undefined}
      className="input-field min-h-[44px] tabular-nums" />
    {(touched || error) && invalid && <p id={`${id}-error`} className="text-error text-body-sm">{message}</p>}
  </div>
}
