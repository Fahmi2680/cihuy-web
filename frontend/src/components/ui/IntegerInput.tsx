import { NumericField, type NumericFieldProps } from './NumericField'
import { parseStockQuantity } from '@/types/index'

export function IntegerInput(props: NumericFieldProps) {
  return <NumericField label="Jumlah" placeholder="Masukkan jumlah" {...props} stripLeadingZeros parse={parseStockQuantity} format={String} />
}
