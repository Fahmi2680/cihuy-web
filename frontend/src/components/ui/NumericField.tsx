import { useId, useState, useRef, useEffect, useLayoutEffect } from 'react'
import type { InputHTMLAttributes } from 'react'

export interface NumericFieldProps {
  label?: string; value: number | null; onChange: (value: number | null) => void
  placeholder?: string; error?: boolean; required?: boolean; min?: number; max?: number
  currency?: boolean
  stripLeadingZeros?: boolean
}
interface Props extends NumericFieldProps, Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'type' | 'max' | 'min'> {
  parse: (text: string) => number | null; format: (value: number) => string
}

const MAX_SAFE_BIGINT = BigInt(Number.MAX_SAFE_INTEGER)
const MIN_SAFE_BIGINT = BigInt(Number.MIN_SAFE_INTEGER)

function groupDigits(digits: string): string {
  const normalized = digits.replace(/^0+(?=\d)/, '')
  return normalized.replace(/\B(?=(\d{3})+(?!\d))/g, '.')
}

function formatGroupedValue(value: number): string {
  return `${value < 0 ? '-' : ''}${groupDigits(String(Math.abs(value)))}`
}

function positionAfterDigits(display: string, digitCount: number): number {
  if (digitCount <= 0) return 0
  let seen = 0
  for (let i = 0; i < display.length; i += 1) {
    if (/\d/.test(display[i])) {
      seen += 1
      if (seen === digitCount) return i + 1
    }
  }
  return display.length
}

function isSingleCharacterEdit(previous: string, next: string): boolean {
  let start = 0
  const shortest = Math.min(previous.length, next.length)
  while (start < shortest && previous[start] === next[start]) start += 1
  let endPrevious = previous.length
  let endNext = next.length
  while (endPrevious > start && endNext > start && previous[endPrevious - 1] === next[endNext - 1]) {
    endPrevious -= 1
    endNext -= 1
  }
  const changedPrevious = endPrevious - start
  const changedNext = endNext - start
  return (changedPrevious === 0 && changedNext === 0) ? false : changedPrevious <= 1 && changedNext <= 1
}

function stripLeadingZeroDraft(raw: string): string {
  // Integer fields never display leading zeros: "07" -> "7", "00" -> "0".
  // A single zero remains valid so explicit zero stays distinguishable from empty.
  if (/^\d+$/.test(raw) && raw.length > 1 && raw.startsWith('0')) return raw.replace(/^0+/, '') || '0'
  return raw
}

function parseDigitSequence(text: string): { value: number | null; display: string; empty: boolean; validPattern: boolean } {
  const sign = text.startsWith('-') ? '-' : ''
  const digits = text.replace(/\D/g, '')
  if (!digits) return { value: null, display: text, empty: false, validPattern: false }
  let value: number | null = null
  try {
    const parsed = BigInt(`${sign}${digits}`)
    value = parsed <= MAX_SAFE_BIGINT && parsed >= MIN_SAFE_BIGINT ? Number(parsed) : null
  } catch {
    value = null
  }
  return { value, display: `${sign}${groupDigits(digits)}`, empty: false, validPattern: true }
}

function parseCurrencyText(text: string): { value: number | null; display: string; empty: boolean; validPattern: boolean } {
  const trimmed = text.trim()
  if (!trimmed) return { value: null, display: '', empty: true, validPattern: true }
  const match = /^(-?)(?:Rp)?(0|[1-9]\d*|[1-9]\d{0,2}(?:\.\d{3})+)$/.exec(trimmed)
  if (!match) return { value: null, display: text, empty: false, validPattern: false }
  const digits = match[2].replace(/\./g, '')
  let value: number | null = null
  try {
    const parsed = BigInt(`${match[1]}${digits}`)
    value = parsed <= MAX_SAFE_BIGINT && parsed >= MIN_SAFE_BIGINT ? Number(parsed) : null
  } catch {
    value = null
  }
  return { value, display: `${match[1]}${groupDigits(digits)}`, empty: false, validPattern: true }
}

export function NumericField({ label, value, onChange, placeholder, error, required, min, max, currency = false, stripLeadingZeros = false, parse, format, ...rest }: Props) {
  const id = useId()
  const input = useRef<HTMLInputElement>(null)
  const pendingCaret = useRef<number | null>(null)
  const [draft, setDraft] = useState<string | null>(null)
  const [touched, setTouched] = useState(false)
  const displayValue = value === null ? '' : currency ? formatGroupedValue(value) : format(value)
  const display = draft ?? displayValue
  const number = (text: string) => {
    const n = parse(text)
    return n === null || (min !== undefined && n < min) || (max !== undefined && n > max) ? null : n
  }
  const inRange = (n: number | null) => n !== null && (min === undefined || n >= min) && (max === undefined || n <= max)
  const currentNumber = currency
    ? (() => { const parsed = parseCurrencyText(display); return parsed.empty ? null : inRange(parsed.value) ? parsed.value : null })()
    : number(display)
  const invalid = Boolean(error || (display.trim() ? currentNumber === null : required))
  const message = !display.trim() && required ? 'Kolom ini wajib diisi.' : 'Nilai tidak valid untuk kolom ini.'
  useEffect(() => { input.current?.setCustomValidity(invalid ? message : '') }, [invalid, message])
  useLayoutEffect(() => {
    if (pendingCaret.current === null || !input.current) return
    const position = Math.min(pendingCaret.current, input.current.value.length)
    input.current.setSelectionRange(position, position)
    pendingCaret.current = null
  }, [display])

  const handleChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const raw = event.currentTarget.value
    setTouched(true)
    const normalized = stripLeadingZeros ? stripLeadingZeroDraft(raw) : raw
    if (!currency) {
      setDraft(normalized)
      onChange(number(normalized))
      return
    }
    const selectionStart = event.currentTarget.selectionStart ?? raw.length
    const digitsBefore = (raw.slice(0, selectionStart).match(/\d/g) ?? []).length
    const trimmedRaw = raw.trim()
    const parsed = isSingleCharacterEdit(display, raw) && /^-?[\d.]*$/.test(trimmedRaw)
      ? parseDigitSequence(trimmedRaw)
      : parseCurrencyText(raw)
    pendingCaret.current = parsed.validPattern
      ? positionAfterDigits(parsed.display, digitsBefore)
      : Math.min(selectionStart, parsed.display.length)
    setDraft(parsed.display)
    onChange(parsed.empty ? null : inRange(parsed.value) ? parsed.value : null)
  }

  return <div className="flex min-w-0 flex-col gap-gutter-xs">
    {label ? (
      <label htmlFor={id} className="font-label text-label-md">{label}{required && <span aria-hidden="true"> *</span>}</label>
    ) : null}
    <div className="relative min-w-0">
      {currency && (
        <span aria-hidden="true" className="pointer-events-none absolute left-gutter-md top-1/2 -translate-y-1/2 select-none font-label text-label-md text-on-surface-variant">Rp</span>
      )}
      <input id={id} ref={input} type="text" inputMode="numeric" required={required} value={display} placeholder={placeholder} {...rest}
        onChange={handleChange}
        onBlur={() => {setTouched(true); if (!display.trim() || currentNumber !== null) setDraft(null)}}
        aria-invalid={(touched || !!error) && invalid} aria-describedby={touched && invalid ? `${id}-error` : undefined}
        className={`input-field min-h-[44px] w-full min-w-0 tabular-nums ${currency ? 'pl-10' : ''}`} />
    </div>
    {(touched || error) && invalid && <p id={`${id}-error`} className="text-error text-body-sm">{message}</p>}
  </div>
}
