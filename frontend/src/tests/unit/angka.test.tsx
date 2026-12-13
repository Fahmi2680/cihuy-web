import { describe, expect, it, vi } from 'vitest'
import { render, fireEvent, screen } from '@testing-library/react'
import { useState } from 'react'
import { formatCurrency, parseCurrency, parseStockQuantity } from '@/types/index'
import { CurrencyInput } from '@/components/ui/CurrencyInput'
import { IntegerInput } from '@/components/ui/IntegerInput'

describe('Nominal rupiah dan stok', () => {
  it.each([[0,'Rp0'],[1000,'Rp1.000'],[48000,'Rp48.000'],[150000,'Rp150.000'],[-85000,'-Rp85.000']] as const)('format dan baca %i', (n, text) => {expect(formatCurrency(n)).toBe(text);expect(parseCurrency(text)).toBe(n)})
  it.each([NaN,Infinity,1.5,Number.MAX_SAFE_INTEGER+1])('tidak membulatkan %s', n => expect(() => formatCurrency(n)).toThrow())
  it.each(['12abc','Rp12a','1,5','12.34','Rp1..000','Rp0.100','Rp-1000','9.007.199.254.740.992','', 'NaN','Infinity'])('tolak nominal %j', s => expect(parseCurrency(s)).toBeNull())
  it.each(['2.5','1,5','12abc','9007199254740992','-1','', 'NaN', 'Infinity'])('tolak stok %j', s => expect(parseStockQuantity(s)).toBeNull())
  it('membedakan nol dan kosong serta menerima nominal tanpa dekorasi', () => { expect(parseStockQuantity('0')).toBe(0);expect(parseCurrency('Rp110.000')).toBe(110000);expect(parseCurrency('110000')).toBe(110000) })
  it('mempertahankan teks ketika mengetik, memformat saat selesai dan menerima penghapusan', () => {
    function Form(){const [n,setN]=useState<number|null>(null); return <CurrencyInput value={n} onChange={setN} required label="Nominal" min={0}/>}
    render(<Form/>); const field=screen.getByRole('textbox',{name:/Nominal/});fireEvent.focus(field); fireEvent.change(field,{target:{value:'110000'}}); expect(field).toHaveValue('110000');fireEvent.blur(field);expect(field).toHaveValue('Rp110.000'); fireEvent.focus(field);fireEvent.change(field,{target:{value:'-1'}});expect(field).toBeInvalid();fireEvent.change(field,{target:{value:''}});expect(field).toHaveValue('');expect(field).toBeInvalid()
  })
  it('meneruskan nol stok tetapi bukan pecahan',()=> { const changed=vi.fn();render(<IntegerInput value={null} label="Fisik" onChange={changed} required/>);const field=screen.getByLabelText(/Fisik/);fireEvent.change(field,{target:{value:'0'}});expect(changed).toHaveBeenLastCalledWith(0);fireEvent.change(field,{target:{value:'2.5'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toBeInvalid() })
})
