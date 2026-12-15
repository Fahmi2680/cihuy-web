import { describe, expect, it, vi } from 'vitest'
import { render, fireEvent, screen } from '@testing-library/react'
import { useState } from 'react'
import { formatCurrency, parseCurrency, parseStockQuantity } from '@/types/index'
import { CurrencyInput } from '@/components/ui/CurrencyInput'
import { IntegerInput } from '@/components/ui/IntegerInput'
import { FormField } from '@/components/ui/FormField'
import { stockMovementLabel, stockMovementVariant } from '@/features/f3/stockMovement'

describe('Nominal rupiah dan stok', () => {
  it.each([[0,'Rp0'],[1000,'Rp1.000'],[48000,'Rp48.000'],[150000,'Rp150.000'],[-85000,'-Rp85.000']] as const)('format dan baca %i', (n, text) => {expect(formatCurrency(n)).toBe(text);expect(parseCurrency(text)).toBe(n)})
  it.each([NaN,Infinity,1.5,Number.MAX_SAFE_INTEGER+1])('tidak membulatkan %s', n => expect(() => formatCurrency(n)).toThrow())
  it.each(['12abc','Rp12a','1,5','12.34','Rp1..000','Rp0.100','Rp-1000','9.007.199.254.740.992','', 'NaN','Infinity'])('tolak nominal %j', s => expect(parseCurrency(s)).toBeNull())
  it.each(['2.5','1,5','12abc','9007199254740992','-1','', 'NaN', 'Infinity'])('tolak stok %j', s => expect(parseStockQuantity(s)).toBeNull())
  it('membedakan nol dan kosong serta menerima nominal tanpa dekorasi', () => { expect(parseStockQuantity('0')).toBe(0);expect(parseCurrency('Rp110.000')).toBe(110000);expect(parseCurrency('110000')).toBe(110000) })
  it('memformat rupiah langsung saat mengetik dengan prefix tetap di luar nilai', () => {
    function Form(){const [n,setN]=useState<number|null>(null); return <CurrencyInput value={n} onChange={setN} required label="Nominal" min={0}/> }
    const {container} = render(<Form/>); const field=screen.getByRole('textbox',{name:/Nominal/}) as HTMLInputElement
    expect(container.textContent).toContain('Rp')
    expect(field.value).not.toContain('Rp')
    for (const [raw, shown] of [['5','5'],['50','50'],['500','500'],['5000','5.000'],['50000','50.000'],['500000','500.000']] as const) {
      fireEvent.change(field,{target:{value:raw}}); expect(field).toHaveValue(shown)
    }
    fireEvent.change(field,{target:{value:'500.0000'}}); expect(field).toHaveValue('5.000.000'); expect(field).toBeValid()
    fireEvent.change(field,{target:{value:'5.000'}}); expect(field).toHaveValue('5.000')
    fireEvent.change(field,{target:{value:'5.0000'}}); expect(field).toHaveValue('50.000'); expect(field).toBeValid()
    fireEvent.change(field,{target:{value:'0'}}); expect(field).toHaveValue('0')
    fireEvent.change(field,{target:{value:''}}); expect(field).toHaveValue(''); expect(field).toBeInvalid()
  })
  it('paste rupiah valid diterima, desimal/malformed tidak dikonversi diam-diam', () => {
    const changed=vi.fn();render(<CurrencyInput value={null} label="Harga" onChange={changed} required min={0}/>);const field=screen.getByLabelText(/Harga/);
    fireEvent.change(field,{target:{value:'Rp50.000'}});expect(changed).toHaveBeenLastCalledWith(50000);expect(field).toHaveValue('50.000')
    fireEvent.change(field,{target:{value:'12.34'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toHaveValue('12.34');expect(field).toBeInvalid()
    fireEvent.change(field,{target:{value:'1,5'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toBeInvalid()
    fireEvent.change(field,{target:{value:'-1'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toBeInvalid()
    fireEvent.change(field,{target:{value:'9007199254740992'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toBeInvalid()
  })
  it('field terbungkus FormField hanya menampilkan satu marker wajib', () => {
    const {container} = render(<FormField label="Harga (Rp)" required><CurrencyInput label="" value={5000} onChange={vi.fn()} min={0} required aria-label="Harga" /></FormField>)
    expect(container.textContent?.match(/\*/g)).toHaveLength(1)
    expect(screen.getByText(/Harga \(Rp\)/)).toBeVisible()
    expect(screen.getByLabelText('Harga')).toHaveValue('5.000')
  })
  it('label kosong pada NumericField tidak me-render label yatim atau asterisk', () => {
    const {container} = render(<IntegerInput label="" value={null} onChange={vi.fn()} required aria-label="Fisik" />)
    expect(container.querySelector('label')).toBeNull()
    expect(container.textContent).not.toContain('*')
    expect(screen.getByLabelText('Fisik')).toBeRequired()
  })
  it('memetakan tipe mutasi stok dengan benar', () => {
    expect(stockMovementLabel('awal')).toBe('Stok awal')
    expect(stockMovementLabel('masuk')).toBe('Masuk')
    expect(stockMovementLabel('keluar')).toBe('Keluar')
    expect(stockMovementLabel('penyesuaian')).toBe('Penyesuaian')
    expect(stockMovementLabel('unknown')).toBe('Tidak diketahui')
    expect(stockMovementVariant('awal')).toBe('warning')
    expect(stockMovementVariant('masuk')).toBe('success')
    expect(stockMovementVariant('keluar')).toBe('neutral')
    expect(stockMovementVariant('unknown')).toBe('neutral')
  })
  it('meneruskan nol stok tetapi bukan pecahan',()=> { const changed=vi.fn();render(<IntegerInput value={null} label="Fisik" onChange={changed} required/>);const field=screen.getByLabelText(/Fisik/);fireEvent.change(field,{target:{value:'0'}});expect(changed).toHaveBeenLastCalledWith(0);fireEvent.change(field,{target:{value:'2.5'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toBeInvalid() })
  it('menggantikan nol awal saat mengetik, termasuk Ctrl+A dan paste', () => {
    function Form(){const [n,setN]=useState<number|null>(0); return <IntegerInput value={n} onChange={setN} label="Jumlah" min={1} required/>}
    render(<Form/>)
    const field=screen.getByLabelText(/Jumlah/) as HTMLInputElement
    expect(field.value).toBe('0')
    fireEvent.change(field,{target:{value:'1'}}); expect(field).toHaveValue('1')
    fireEvent.change(field,{target:{value:'25'}}); expect(field).toHaveValue('25')
    fireEvent.change(field,{target:{value:'100'}}); expect(field).toHaveValue('100')
    fireEvent.change(field,{target:{value:'0'}}); expect(field).toHaveValue('0')
    fireEvent.change(field,{target:{value:'07'}}); expect(field).toHaveValue('7')
    fireEvent.change(field,{target:{value:'00'}}); expect(field).toHaveValue('0')
  })
  it('tidak mengubah input non-integer dan tetap menolak nilai tidak valid', () => {
    const changed=vi.fn();render(<IntegerInput value={null} label="Fisik" onChange={changed} required min={1}/>);const field=screen.getByLabelText(/Fisik/);
    fireEvent.change(field,{target:{value:'2.5'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toBeInvalid()
    fireEvent.change(field,{target:{value:'-3'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toBeInvalid()
    fireEvent.change(field,{target:{value:'9007199254740992'}});expect(changed).toHaveBeenLastCalledWith(null);expect(field).toBeInvalid()
  })
})
