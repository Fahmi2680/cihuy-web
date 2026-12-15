import { NumericField, type NumericFieldProps } from './NumericField'
import { parseCurrency, formatCurrency } from '@/types/index'

export function CurrencyInput(props: NumericFieldProps) {
  return <NumericField label="Nominal" placeholder="Masukkan nominal" {...props} currency parse={parseCurrency} format={formatCurrency} />
}
