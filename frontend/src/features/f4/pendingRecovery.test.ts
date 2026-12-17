import { describe, expect, it } from 'vitest'
import type { SaleRejection } from '@/types/index'
import { matchingRejection, validStatusRejection } from './pendingRecovery'
import type { PendingSaleRecord } from './pendingSale'

const fingerprint = 'f'.repeat(64)
const record: PendingSaleRecord = {
  key: '11111111-1111-4111-8111-111111111111',
  fingerprint,
  owner: 'kasir1',
  payload: {
    key: '11111111-1111-4111-8111-111111111111',
    shift: 1,
    items: [{ catalog_id: 1, qty: 1 }],
    payment_method: 'Tunai',
    cash_amount: 20000,
    qr_amount: 0,
    received: 20000,
    confirmed: true,
    expected_total: 20000,
  },
  createdAt: 1730000000000,
}

function rejection(overrides: Partial<SaleRejection> = {}): SaleRejection {
  return {
    idempotency_key: record.key,
    fingerprint,
    owner: 'kasir1',
    rejection_status: 'definitive_rejection',
    error_code: 'INSUFFICIENT_STOCK',
    rejected_at: '2026-12-17T12:00:00+07:00',
    ...overrides,
  }
}

function errorWith(rejection?: SaleRejection): unknown {
  return {
    type: 'UNKNOWN',
    message: 'Transaksi ditolak',
    status: 409,
    retryable: false,
    ...(rejection ? { rejection } : {}),
  }
}

describe('pendingRecovery', () => {
  it('accepts a rejection that matches key, fingerprint and owner', () => {
    expect(matchingRejection(errorWith(rejection()), record.key, fingerprint, 'kasir1')).toEqual(rejection())
  })

  it('rejects a rejection for another key, fingerprint or owner', () => {
    expect(matchingRejection(errorWith(rejection({ idempotency_key: 'other' })), record.key, fingerprint, 'kasir1')).toBeNull()
    expect(matchingRejection(errorWith(rejection({ fingerprint: 'a'.repeat(64) })), record.key, fingerprint, 'kasir1')).toBeNull()
    expect(matchingRejection(errorWith(rejection({ owner: 'kasir2' })), record.key, fingerprint, 'kasir1')).toBeNull()
  })

  it('rejects non-definitive rejections and errors without metadata', () => {
    expect(matchingRejection(errorWith(rejection({ rejection_status: 'conflict' })), record.key, fingerprint, 'kasir1')).toBeNull()
    expect(matchingRejection(errorWith(), record.key, fingerprint, 'kasir1')).toBeNull()
  })

  it('accepts a matching definitive rejection from status and rejects mismatched metadata', () => {
    const result = { ok: true as const, state: 'definitive_rejection' as const, rejection: rejection() }
    expect(validStatusRejection(result, record)).toEqual(rejection())
    expect(
      validStatusRejection(
        { ok: true, state: 'definitive_rejection', rejection: rejection({ owner: 'kasir2' }) },
        record,
      ),
    ).toBeNull()
    expect(
      validStatusRejection(
        { ok: true, state: 'definitive_rejection', rejection: rejection({ fingerprint: 'a'.repeat(64) }) },
        record,
      ),
    ).toBeNull()
    expect(validStatusRejection({ ok: true, state: 'conflict' }, record)).toBeNull()
  })
})