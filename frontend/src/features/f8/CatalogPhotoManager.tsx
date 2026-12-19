import { useState } from 'react'
import type { CatalogItem } from '@/features/f3/api'
import { deleteProductPhoto, uploadProductPhoto } from '@/api/client'
import { Button, Alert } from '@/components/ui'
import { ProductImage } from './ProductImage'

export function CatalogPhotoManager({
  product,
  onUpdated,
  notice,
  onNotice,
}: {
  product: CatalogItem
  onUpdated: () => void
  notice: string | null
  onNotice: (message: string | null) => void
}) {
  const [uploading, setUploading] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleFile = async (file: File) => {
    setUploading(true)
    setError(null)
    onNotice(null)
    try {
      const result = await uploadProductPhoto(product.id, file, Boolean(product.photo_ref))
      if (!result) throw new Error('Upload foto gagal atau respons server tidak lengkap.')
      onNotice('Foto produk berhasil disimpan.')
      onUpdated()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Upload foto gagal.')
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async () => {
    if (!product.photo_ref || deleting) return
    setDeleting(true)
    setError(null)
    onNotice(null)
    try {
      const result = await deleteProductPhoto(product.id)
      if (!result) throw new Error('Hapus foto gagal atau respons server tidak lengkap.')
      onNotice('Foto produk dihapus.')
      onUpdated()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Hapus foto gagal.')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="flex flex-col gap-gutter-md sm:flex-row sm:items-start">
      <ProductImage product={product} className="h-24 w-24 rounded border border-border-outline-variant object-cover" />
      <div className="flex min-w-0 flex-1 flex-col gap-gutter-sm">
        <div>
          <div className="font-title text-title-md">{product.name}</div>
          <div className="font-body text-body-sm text-on-surface-variant">
            {product.photo_ref ? 'Foto produk tersimpan.' : 'Belum ada foto; placeholder akan ditampilkan.'}
          </div>
        </div>
        {error && <Alert title="Foto produk" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}
        {notice && <Alert title="Foto produk" variant="success" message={notice} dismissible onDismiss={() => onNotice(null)} />}
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <label className="inline-flex min-h-[40px] cursor-pointer items-center rounded border border-border-outline-variant px-gutter-sm font-body text-body-sm hover:bg-surface-low">
            {uploading ? 'Mengunggah…' : product.photo_ref ? 'Ganti Foto' : 'Unggah Foto'}
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="sr-only"
              disabled={uploading || deleting}
              data-testid="catalog-photo-input"
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) void handleFile(file)
              }}
            />
          </label>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleDelete()}
            disabled={!product.photo_ref || deleting || uploading}
            data-testid="catalog-photo-delete"
          >
            {deleting ? 'Menghapus…' : 'Hapus Foto'}
          </Button>
        </div>
        <p className="font-body text-xs text-on-surface-variant">
          Format: JPEG, PNG, atau WebP; maksimum 5 MB dan 2048 × 2048 piksel. Hanya owner yang dapat mengubah.
        </p>
      </div>
    </div>
  )
}