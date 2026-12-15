import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  clearDeliveryAllocationDraft,
  ensureDeliveryAllocationDraft,
  getDeliveryAllocationKey,
  readDeliveryAllocationDraft,
  saveDeliveryAllocationRef,
} from './deliveryReference'

describe('F3-ENH-01 delivery allocation draft', () => {
  afterEach(() => {
    sessionStorage.clear()
    vi.restoreAllMocks()
  })

  it('reuses the same operation id for the same owner and shift', () => {
    let n = 0
    const first = ensureDeliveryAllocationDraft('kasir.a', 42, () => `op-test-${++n}-aaaa`)
    const second = ensureDeliveryAllocationDraft('kasir.a', 42, () => `op-test-${++n}-bbbb`)
    expect(first.operationId).toBe('op-test-1-aaaa')
    expect(second.operationId).toBe(first.operationId)
    expect(second.existing).toBe(true)
    expect(n).toBe(1)
  })

  it('isolates drafts per owner and per shift', () => {
    const a = ensureDeliveryAllocationDraft('kasir.a', 42, () => 'op-owner-a-1')
    const b = ensureDeliveryAllocationDraft('kasir.b', 42, () => 'op-owner-b-1')
    const c = ensureDeliveryAllocationDraft('kasir.a', 43, () => 'op-shift43-1')
    expect(new Set([a.operationId, b.operationId, c.operationId]).size).toBe(3)
    expect(getDeliveryAllocationKey('kasir.a', 42)).not.toContain('csrf')
  })

  it('clears the draft so the next operation gets a new id', () => {
    ensureDeliveryAllocationDraft('kasir.a', 42, () => 'op-first-001')
    clearDeliveryAllocationDraft('kasir.a', 42)
    expect(readDeliveryAllocationDraft('kasir.a', 42)).toBeNull()
    const next = ensureDeliveryAllocationDraft('kasir.a', 42, () => 'op-second-02')
    expect(next.operationId).toBe('op-second-02')
  })

  it('fails closed when storage cannot persist the operation id', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
    const result = ensureDeliveryAllocationDraft('kasir.a', 42, () => 'op-blocked-01')
    expect(result.operationId).toBeNull()
    expect(result.storageFailed).toBe(true)
  })

  it('stores the allocated reference as display cache', () => {
    ensureDeliveryAllocationDraft('kasir.a', 42, () => 'op-cache-0001')
    saveDeliveryAllocationRef('kasir.a', 42, 'op-cache-0001', 'KRM-15122026-01', '2026-12-15')
    expect(readDeliveryAllocationDraft('kasir.a', 42)).toEqual({
      operationId: 'op-cache-0001', ref: 'KRM-15122026-01', businessDate: '2026-12-15',
    })
  })
})
