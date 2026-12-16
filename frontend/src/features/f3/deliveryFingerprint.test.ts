// F3-EXT #98/#102: golden vectors fingerprint TypeScript harus identik
// dengan backend (backend/test_f3_ext_migration.py membuktikan digest sama).
import { describe, it, expect } from 'vitest'
import { canonicalDeliveryPayload, deliveryFingerprint, type DeliveryFingerprintArgs } from '@/api/client'

const base: DeliveryFingerprintArgs = {
  branch_id: 'PLAJU',
  duty_id: 17,
  receiver: 'kasir1',
  ref: 'KRM-15122026-01',
  source: null,
  note: 'uji coba',
  items: [
    { catalog_id: 5, quantity: 100 },
    { catalog_id: 8, quantity: 10 },
  ],
}

describe('canonical delivery fingerprint (F3-EXT)', () => {
  it('matches the backend golden vector byte-for-byte', async () => {
    expect(canonicalDeliveryPayload(base)).toBe(
      '{"branch_id":"PLAJU","duty_id":17,"items":[{"catalog_id":5,"quantity":100},{"catalog_id":8,"quantity":10}],"note":"uji coba","receiver":"kasir1","ref":"KRM-15122026-01","source":null,"v":"f3ext-krm-v1"}',
    )
    await expect(deliveryFingerprint(base)).resolves.toBe(
      '865f42de0798fb967aed336305e963f6e715683b70cdde368b160ef05a1bc41b',
    )
  })

  it('is invariant to item reordering', async () => {
    const reordered = { ...base, items: [...base.items].reverse() }
    await expect(deliveryFingerprint(reordered)).resolves.toBe(await deliveryFingerprint(base))
  })

  it('normalizes omitted, null, and empty source/note identically', async () => {
    const reference = await deliveryFingerprint(base)
    await expect(deliveryFingerprint({ ...base, source: '' })).resolves.toBe(reference)
    await expect(deliveryFingerprint({ ...base, source: undefined, note: 'uji coba' })).resolves.toBe(reference)
  })

  it('normalizes Unicode to NFC (composed equals decomposed)', async () => {
    const composed = { ...base, note: 'café' }
    const decomposed = { ...base, note: 'café' }
    await expect(deliveryFingerprint(decomposed)).resolves.toBe(await deliveryFingerprint(composed))
  })

  it('changes digest when any payload field changes', async () => {
    const reference = await deliveryFingerprint(base)
    await expect(deliveryFingerprint({ ...base, ref: 'KRM-15122026-02' })).resolves.not.toBe(reference)
    await expect(deliveryFingerprint({ ...base, receiver: 'kasir2' })).resolves.not.toBe(reference)
    await expect(deliveryFingerprint({ ...base, items: [{ catalog_id: 5, quantity: 101 }, { catalog_id: 8, quantity: 10 }] })).resolves.not.toBe(reference)
  })
})
