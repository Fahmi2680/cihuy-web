// F3-C: Manajemen katalog & komposisi paket (SCR-O-04/05/06/07) — Owner.
import { useCallback, useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import {
  listCatalog,
  addCatalog,
  updateCatalog,
  listPackageComposition,
  addPackageComposition,
  type CatalogItem,
  type PackageCompositionItem,
} from '@/features/f3/api'
import { Button, FormField, IntegerInput, CurrencyInput, TextInput, Alert, LoadingSkeleton, StatusBadge, EmptyState } from '@/components/ui'
import { Header } from '@/components/layout/Header'
import { isApiError } from '@/api/client'
import { formatCurrency } from '@/types/index'

export function CatalogPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [products, setProducts] = useState<CatalogItem[]>([])
  const [compositions, setCompositions] = useState<PackageCompositionItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  // add form
  const [name, setName] = useState('')
  const [price, setPrice] = useState<number | null>(0)
  const [type, setType] = useState('eceran')
  const [unit, setUnit] = useState('pcs')
  const [submitting, setSubmitting] = useState(false)

  // edit form
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editName, setEditName] = useState('')
  const [editPrice, setEditPrice] = useState<number | null>(0)
  const [editActive, setEditActive] = useState(1)

  // composition add form
  const [pkgId, setPkgId] = useState<number | null>(null)
  const [compId, setCompId] = useState<number | null>(null)
  const [compQty, setCompQty] = useState<number | null>(8)
  const [uncertain, setUncertain] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [cat, comp] = await Promise.all([listCatalog(), listPackageComposition()])
      setProducts(cat?.catalog ?? [])
      setCompositions(comp?.package_composition ?? [])
      setError(null)
    } catch {
      setError('Gagal memuat katalog.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const handleAdd = async (event: React.FormEvent) => {
    event.preventDefault()
    if (price === null || !name.trim() || !unit.trim()) {
      setError('Nama, harga, dan unit wajib diisi; harga harus > 0.')
      return
    }
    setSubmitting(true)
    setError(null)
    setNotice(null)
    try {
      const res = await addCatalog({ name: name.trim(), price, type, unit: unit.trim() })
      if (!res) { setError('Sesi tidak berlaku.'); return }
      setNotice(`Produk "${name.trim()}" ditambahkan (id ${res.id}).`)
      setName('')
      setPrice(0)
      await load()
    } catch (e) {
      if (isApiError(e) && e.type === 'BACKEND_UNAVAILABLE') setUncertain(true)
      setError(e instanceof Error ? e.message : 'Gagal menambah produk.')
    } finally {
      setSubmitting(false)
    }
  }

  const startEdit = (p: CatalogItem) => {
    setEditingId(p.id)
    setEditName(p.name)
    setEditPrice(p.price)
    setEditActive(p.is_active)
  }

  const handleUpdate = async (event: React.FormEvent) => {
    event.preventDefault()
    if (editingId === null || editPrice === null || !editName.trim()) {
      setError('Lengkapi data edit.')
      return
    }
    setSubmitting(true)
    setError(null)
    setNotice(null)
    try {
      const res = await updateCatalog({ id: editingId, name: editName.trim(), price: editPrice, is_active: editActive })
      if (!res) { setError('Sesi tidak berlaku.'); return }
      setNotice('Produk diperbarui.')
      setEditingId(null)
      await load()
    } catch (e) {
      if (isApiError(e) && e.type === 'BACKEND_UNAVAILABLE') setUncertain(true)
      setError(e instanceof Error ? e.message : 'Gagal memperbarui produk.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleAddComposition = async (event: React.FormEvent) => {
    event.preventDefault()
    if (pkgId === null || compId === null || compQty === null) {
      setError('Pilih paket, komponen, dan jumlah.')
      return
    }
    if (compId !== 5 || compQty !== 8) {
      setError('Komponen paket hanya stok internal gabungan dengan jumlah 8 pcs per paket.')
      return
    }
    setSubmitting(true)
    setError(null)
    setNotice(null)
    try {
      const res = await addPackageComposition({ package_id: pkgId, component_id: compId, quantity: compQty })
      if (!res) { setError('Sesi tidak berlaku.'); return }
      setNotice('Komposisi paket ditambahkan.')
      await load()
    } catch (e) {
      if (isApiError(e) && e.type === 'BACKEND_UNAVAILABLE') setUncertain(true)
      setError(e instanceof Error ? e.message : 'Gagal menambahkan komposisi.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return <LoadingSkeleton rows={8} />

  const packages = products.filter((p) => p.type === 'paket')
  const components = products.filter((p) => p.id === 5)

  return (
    <div>
      <Header title="Manajemen Katalog" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-lg max-w-4xl">

      {error && <Alert title="Tidak dapat memproses" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}
      {notice && <Alert title="Selesai" variant="success" message={notice} dismissible onDismiss={() => setNotice(null)} />}
      {uncertain && <Alert title="Hasil belum pasti" variant="warning" message="Periksa daftar katalog/komposisi sebelum mengirim ulang; data isian dipertahankan." />}

      <section className="flex flex-col gap-gutter-md rounded border border-border-outline-variant p-gutter-md">
        <h2 className="font-title text-title-lg">Tambah Produk</h2>
        <form onSubmit={handleAdd} className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-md">
          <FormField label="Nama produk" required>
            <TextInput label="" value={name} onChange={(e) => setName(e.target.value)} required aria-label="Nama produk" data-testid="catalog-name" />
          </FormField>
          <FormField label="Harga (Rp)" required>
            <CurrencyInput label="" value={price} onChange={setPrice} min={1} placeholder="0" required aria-label="Harga" data-testid="catalog-price" />
          </FormField>
          <FormField label="Tipe">
            <select value={type} onChange={(e) => setType(e.target.value)} className="input-field min-h-[44px]" aria-label="Tipe produk" data-testid="catalog-type">
              <option value="eceran">Eceran</option>
              <option value="paket">Paket</option>
            </select>
          </FormField>
          <FormField label="Unit" required>
            <TextInput label="" value={unit} onChange={(e) => setUnit(e.target.value)} required aria-label="Unit" data-testid="catalog-unit" />
          </FormField>
          <div className="sm:col-span-2 flex gap-gutter-sm">
            <Button type="submit" variant="primary" loading={submitting} disabled={submitting}>Tambah Produk</Button>
          </div>
        </form>
      </section>

      <section className="flex flex-col gap-gutter-md rounded border border-border-outline-variant p-gutter-md">
        <h2 className="font-title text-title-lg">Daftar Produk</h2>
        {products.length === 0 ? (
          <EmptyState icon="restaurant_menu" title="Belum ada produk" description="Tambah produk di atas." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-body-sm">
              <thead>
                <tr className="text-left font-label text-label-md text-on-surface-variant">
                  <th className="py-gutter-xs">ID</th><th className="py-gutter-xs">Nama</th><th className="py-gutter-xs">Harga</th>
                  <th className="py-gutter-xs">Tipe</th><th className="py-gutter-xs">Aktif</th><th className="py-gutter-xs">Aksi</th>
                </tr>
              </thead>
              <tbody>
                {products.map((p) => (
                  <tr key={p.id} className="border-t border-border-outline-variant">
                    <td className="py-gutter-sm tabular-nums">{p.id}</td>
                    <td className="py-gutter-sm">{p.name}</td>
                    <td className="py-gutter-sm tabular-nums">{formatCurrency(p.price)}</td>
                    <td className="py-gutter-sm">{p.type === 'paket' ? 'Paket' : 'Eceran'}</td>
                    <td className="py-gutter-sm"><StatusBadge variant={p.is_active ? 'success' : 'neutral'}>{p.is_active ? 'Aktif' : 'Nonaktif'}</StatusBadge></td>
                    <td className="py-gutter-sm">
                      {p.id === 5 ? (
                        <StatusBadge variant="neutral">Internal</StatusBadge>
                      ) : (
                        <Button variant="outline" size="sm" onClick={() => startEdit(p)}>Edit</Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {editingId !== null && (
        <section className="flex flex-col gap-gutter-md rounded border border-primary p-gutter-md">
          <h2 className="font-title text-title-lg">Edit Produk (#{editingId})</h2>
          <form onSubmit={handleUpdate} className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-md">
            <FormField label="Nama" required>
              <TextInput label="" value={editName} onChange={(e) => setEditName(e.target.value)} required aria-label="Nama produk" />
            </FormField>
            <FormField label="Harga (Rp)" required>
              <CurrencyInput label="" value={editPrice} onChange={setEditPrice} min={1} required aria-label="Harga" />
            </FormField>
            <FormField label="Aktif">
              <select value={editActive} onChange={(e) => setEditActive(Number(e.target.value))} className="input-field min-h-[44px]" aria-label="Aktif">
                <option value={1}>Aktif</option>
                <option value={0}>Nonaktif</option>
              </select>
            </FormField>
            <div className="sm:col-span-3 flex gap-gutter-sm">
              <Button type="submit" variant="primary" loading={submitting} disabled={submitting}>Simpan Perubahan</Button>
              <Button type="button" variant="ghost" onClick={() => setEditingId(null)}>Batal</Button>
            </div>
          </form>
        </section>
      )}

      <section className="flex flex-col gap-gutter-md rounded border border-border-outline-variant p-gutter-md">
        <h2 className="font-title text-title-lg">Komposisi Paket</h2>
        <form onSubmit={handleAddComposition} className="grid grid-cols-1 sm:grid-cols-4 gap-gutter-md items-end">
          <FormField label="Paket" required>
            <select value={pkgId ?? ''} onChange={(e) => setPkgId(Number(e.target.value))} className="input-field min-h-[44px]" aria-label="Paket">
              <option value="">Pilih paket</option>
              {packages.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </FormField>
          <FormField label="Komponen" required>
            <select value={compId ?? ''} onChange={(e) => setCompId(Number(e.target.value))} className="input-field min-h-[44px]" aria-label="Komponen">
              <option value="">Pilih komponen</option>
              {components.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </FormField>
          <FormField label="Jumlah (pcs)" required>
            <IntegerInput label="" value={compQty} onChange={setCompQty} min={1} required aria-label="Jumlah komponen" />
          </FormField>
          <Button type="submit" variant="secondary" loading={submitting} disabled={submitting}>Tambah Komposisi</Button>
        </form>
        {compositions.length === 0 ? (
          <EmptyState icon="share" title="Belum ada komposisi" description="Tambahkan komposisi paket di atas." />
        ) : (
          <ul className="flex flex-col gap-gutter-xs">
            {compositions.map((c) => (
              <li key={`${c.package_id}-${c.component_id}`} className="font-body text-body-sm">
                Paket #{c.package_id} → {c.component_name} × {c.quantity} pcs
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
    </div>
  )
}