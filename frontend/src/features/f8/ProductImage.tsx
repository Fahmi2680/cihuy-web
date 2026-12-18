import { useState } from 'react'
import type { CatalogItem } from '@/features/f3/api'

export function ProductImage({
  product,
  className = 'h-16 w-16 shrink-0 rounded border border-border-outline-variant object-cover',
  alt,
}: {
  product: CatalogItem
  className?: string
  alt?: string
}) {
  const [failed, setFailed] = useState(false)
  if (!product.photo_ref || failed) {
    return (
      <div
        className={`${className} flex items-center justify-center bg-surface-low text-on-surface-variant`}
        role="img"
        aria-label={alt ?? `Tanpa foto ${product.name}`}
        data-testid="product-photo-placeholder"
      >
        <span aria-hidden="true">🖼️</span>
      </div>
    )
  }
  return (
    <img
      src={`/api/catalog-photo/${product.photo_ref}`}
      alt={alt ?? `Foto ${product.name}`}
      className={`${className} object-cover`}
      loading="lazy"
      decoding="async"
      data-testid="product-photo"
      onError={() => setFailed(true)}
    />
  )
}