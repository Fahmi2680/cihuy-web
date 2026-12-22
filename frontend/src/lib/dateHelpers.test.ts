import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { todayISO, periodRequest, last7DaysWIB } from './dateHelpers'

describe('dateHelpers — periode berlabel WIB', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    // Kamis, 15 Januari 2026, 23:30 WIB (= 16:30 UTC)
    vi.setSystemTime(new Date('2026-01-15T16:30:00Z'))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('todayISO mengembalikan tanggal WIB, bukan waktu lokal server', () => {
    expect(todayISO()).toBe('2026-01-15')
  })

  it('periodRequest today mengirim date tunggal WIB', () => {
    expect(periodRequest('today')).toEqual({ date: '2026-01-15' })
  })

  it('periodRequest yesterday mengirim tanggal kemarin menurut WIB', () => {
    expect(periodRequest('yesterday')).toEqual({ date: '2026-01-14' })
  })

  it('last7DaysWIB mengembalikan 7 tanggal WIB termasuk hari ini, urutan kuno ke baru', () => {
    expect(last7DaysWIB()).toEqual([
      '2026-01-09', '2026-01-10', '2026-01-11', '2026-01-12',
      '2026-01-13', '2026-01-14', '2026-01-15',
    ])
  })

  it('periodRequest last7days mengirim rentang tanggal 7 hari, bukan satu tanggal', () => {
    expect(periodRequest('last7days')).toEqual({ date_from: '2026-01-09', date_to: '2026-01-15' })
  })

  it('periodRequest thismonth mengembalikan periode bulan ini', () => {
    expect(periodRequest('thismonth')).toEqual({ period: '2026-01' })
  })
})
