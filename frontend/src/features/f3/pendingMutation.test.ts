import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { createElement } from 'react'
import { PendingMutationPanel } from './PendingMutationPanel'
import {
  classifyDeliveryMutationOutcome,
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

  it('klasifikasi delivery memisahkan 409 dari penolakan definitif', () => {
    expect(classifyDeliveryMutationOutcome({ type: 'UNKNOWN', status: 409, message: 'x', retryable: false })).toBe('conflict')
    expect(classifyDeliveryMutationOutcome({ type: 'UNKNOWN', status: 400, message: 'x', retryable: false })).toBe('definitive')
    expect(classifyDeliveryMutationOutcome({ type: 'UNKNOWN', status: 422, message: 'x', retryable: false })).toBe('definitive')
    expect(classifyDeliveryMutationOutcome({ type: 'UNAUTHENTICATED', status: 401, message: 'x', retryable: false })).toBe('uncertain')
    expect(classifyDeliveryMutationOutcome({ type: 'FORBIDDEN', status: 403, message: 'x', retryable: false })).toBe('uncertain')
    expect(classifyDeliveryMutationOutcome({ type: 'RATE_LIMITED', status: 429, message: 'x', retryable: true })).toBe('uncertain')
    expect(classifyDeliveryMutationOutcome({ type: 'BACKEND_UNAVAILABLE', status: 503, message: 'x', retryable: true })).toBe('uncertain')
    expect(classifyDeliveryMutationOutcome(new Error('Respons sukses tidak lengkap'))).toBe('uncertain')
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

  it('kegagalan sessionStorage ditandai agar halaman tidak mengirim mutasi', () => {
    const spy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('penuh') })
    try {
      const record = writePendingMutation('kasir.a', { kind: 'delivery', owner: 'kasir.a', payload: { shift: 42, ref: 'X', qty: 1 } })
      expect(record.storageFailed).toBe(true)
    } finally {
      spy.mockRestore()
    }
  })
})

describe('gerbang bukti panel rekonsiliasi', () => {
  const base = {
    title: 'Hasil belum pasti', summary: 'Ringkasan', checkLabel: 'Periksa bukti', onCheck: vi.fn(),
    onOutcomeChange: vi.fn(), onAttestedChange: vi.fn(), onComplete: vi.fn(),
  }
  it('tanpa bukti atau bukti gagal, atestasi saja tidak mengaktifkan penyelesaian', () => {
    const { rerender } = render(createElement(PendingMutationPanel, { ...base, evidenceText: null, outcome: 'recorded' as const, attested: true, expectedOutcome: null }))
    expect(screen.getByRole('button', { name: /Selesai — mulai dari formulir kosong/ })).toBeDisabled()
    rerender(createElement(PendingMutationPanel, { ...base, evidenceText: 'Bukti gagal', evidenceFailed: true, outcome: 'recorded' as const, attested: true, expectedOutcome: 'recorded' as const }))
    expect(screen.getByRole('button', { name: /Selesai — mulai dari formulir kosong/ })).toBeDisabled()
  })
  it('bukti berhasil yang cocok dengan pilihan mengaktifkan penyelesaian', () => {
    render(createElement(PendingMutationPanel, { ...base, evidenceText: 'Bukti cocok', outcome: 'recorded' as const, attested: true, expectedOutcome: 'recorded' as const }))
    expect(screen.getByRole('button', { name: /Selesai — mulai dari formulir kosong/ })).toBeEnabled()
  })
})
