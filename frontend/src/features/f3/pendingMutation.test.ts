import { afterEach, describe, expect, it } from 'vitest'
import {
  classifyMutationOutcome,
  clearPendingMutation,
  freezeExactPayload,
  getPendingStorageKey,
  isSafeIntegerValue,
  readPendingMutation,
  writePendingMutation,
} from './pendingMutation'

afterEach(() => {
  clearPendingMutation('owner.a', 'delivery')
  clearPendingMutation('kasir.a', 'delivery')
  sessionStorage.clear()
})

describe('klasifikasi hasil mutasi R03', () => {
  it('hanya HTTP 4xx definitif (selain 429) yang membuka kunci', () => {
    expect(classifyMutationOutcome({ type: 'UNKNOWN', status: 400, message: 'x', retryable: false })).toBe('definitive')
    expect(classifyMutationOutcome({ type: 'UNKNOWN', status: 409, message: 'x', retryable: false })).toBe('definitive')
    expect(classifyMutationOutcome({ type: 'UNAUTHENTICATED', status: 401, message: 'x', retryable: false })).toBe('definitive')
    expect(classifyMutationOutcome({ type: 'RATE_LIMITED', status: 429, message: 'x', retryable: true })).toBe('uncertain')
  })

  it('jaringan, 5xx, respons sukses malformed, dan error lokal tetap tidak pasti', () => {
    expect(classifyMutationOutcome({ type: 'BACKEND_UNAVAILABLE', status: 0, message: 'x', retryable: true })).toBe('uncertain')
    expect(classifyMutationOutcome({ type: 'BACKEND_UNAVAILABLE', status: 503, message: 'x', retryable: true })).toBe('uncertain')
    expect(classifyMutationOutcome({ type: 'UNKNOWN', status: 200, message: 'x', retryable: false })).toBe('uncertain')
    expect(classifyMutationOutcome(new Error('Respons sukses tidak lengkap'))).toBe('uncertain')
  })

  it('hanya bilangan bulat aman yang diterima sebagai field sukses', () => {
    expect(isSafeIntegerValue(0)).toBe(true)
    expect(isSafeIntegerValue(-3)).toBe(true)
    expect(isSafeIntegerValue(1.5)).toBe(false)
    expect(isSafeIntegerValue(Number.MAX_SAFE_INTEGER + 1)).toBe(false)
    expect(isSafeIntegerValue('12')).toBe(false)
  })
})

describe('penyimpanan mutasi tertunda R03', () => {
  it('mengunci payload persis berdasarkan pemilik dan jenis operasi', () => {
    const payload = freezeExactPayload({ shift: 42, ref: 'R03-1', qty: 40 })
    writePendingMutation('kasir.a', { kind: 'delivery', owner: 'kasir.a', payload, createdAt: 123 })

    expect(readPendingMutation('kasir.a', 'delivery')?.payload).toEqual({ shift: 42, ref: 'R03-1', qty: 40 })
    expect(readPendingMutation('owner.a', 'delivery')).toBeNull()
    expect(getPendingStorageKey('kasir.a', 'delivery')).toContain('kasir.a')
    expect(sessionStorage.getItem(getPendingStorageKey('kasir.a', 'delivery'))).not.toContain('csrf')
    expect(sessionStorage.getItem(getPendingStorageKey('kasir.a', 'delivery'))).not.toContain('session_token')

    clearPendingMutation('kasir.a', 'delivery')
    expect(readPendingMutation('kasir.a', 'delivery')).toBeNull()
  })

  it('payload beku tidak berubah ketika objek sumber dimutasi kemudian', () => {
    const source = { shift: 42, preview: { expected: 165000, stock: 136 } }
    const frozen = freezeExactPayload(source)
    source.shift = 99
    source.preview.expected = 1

    expect(frozen).toEqual({ shift: 42, preview: { expected: 165000, stock: 136 } })
    expect(Object.isFrozen(frozen)).toBe(true)
    expect(Object.isFrozen(frozen.preview)).toBe(true)
  })
})
