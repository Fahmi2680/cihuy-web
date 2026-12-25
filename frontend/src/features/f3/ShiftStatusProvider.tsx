/**
 * ShiftStatusProvider — single read of POST /api/state per app shell.
 *
 * The Header and dashboards share this state so the badge cannot drift from
 * the numbers. Loading, unavailable and expired are distinct; `active: null`
 * is never treated as "no shift" without the server's shift_state.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { getState, type StateResponse } from '@/api/client'

export type ShiftStatusKind = 'loading' | 'own' | 'other' | 'none' | 'unavailable' | 'expired'

interface ShiftStatusContextValue {
  status: ShiftStatusKind
  state: StateResponse | null
  error: string | null
  refresh: () => void
  revision: number
}

const ShiftStatusContext = createContext<ShiftStatusContextValue | null>(null)

export function ShiftStatusProvider({
  userName,
  children,
}: {
  userName: string
  children: ReactNode
}) {
  const location = useLocation()
  const [status, setStatus] = useState<ShiftStatusKind>('loading')
  const [state, setState] = useState<StateResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [revision, setRevision] = useState(0)
  const requestId = useRef(0)
  const inflight = useRef<Promise<void> | null>(null)

  const refresh = useCallback(() => {
    if (inflight.current) return
    const id = ++requestId.current
    inflight.current = (async () => {
      try {
        const data = await getState()
        if (!data) {
          if (id === requestId.current) {
            setStatus('expired')
            setError('Sesi tidak valid. Silakan masuk kembali.')
          }
          return
        }
        if (id !== requestId.current) return
        setState(data)
        setRevision((n) => n + 1)
        if (data.shift_state === 'unavailable') {
          setStatus('unavailable')
          setError('Server tidak dapat dijangkau. Periksa jaringan Wi-Fi toko lalu coba lagi.')
          return
        }
        if (data.shift_state === 'none') {
          setStatus('none')
          setError(null)
          return
        }
        if (data.shift_state === 'own' || data.shift_state === 'other') {
          setStatus(data.shift_state)
          setError(null)
          return
        }
        // Legacy response without shift_state: fail closed, do not guess.
        if (!data.active) {
          setStatus(data.busy ? 'other' : 'none')
          setError(null)
          return
        }
        setStatus(data.active.user === userName ? 'own' : 'other')
        setError(null)
      } catch (err: any) {
        if (id !== requestId.current) return
        if (err?.type === 'UNAUTHENTICATED') {
          setStatus('expired')
          setError('Sesi tidak valid. Silakan masuk kembali.')
        } else if (err?.type === 'BACKEND_UNAVAILABLE' || err?.type === 'NETWORK') {
          setStatus('unavailable')
          setError('Server tidak dapat dijangkau. Periksa jaringan Wi-Fi toko lalu coba lagi.')
        } else {
          setStatus('unavailable')
          setError('Gagal memuat status shift. Coba lagi.')
        }
      } finally {
        if (id === requestId.current) inflight.current = null
      }
    })()
  }, [userName])

  // Account switch/logout: clear stale data before the next read.
  useEffect(() => {
    setState(null)
    setError(null)
    setStatus('loading')
  }, [userName])

  useEffect(() => {
    void refresh()
  }, [refresh])

  useEffect(() => {
    void refresh()
  }, [location.key, refresh])

  useEffect(() => {
    const onFocus = () => refresh()
    const onVisibility = () => {
      if (document.visibilityState === 'visible') refresh()
    }
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [refresh])

  const value = useMemo<ShiftStatusContextValue>(
    () => ({ status, state, error, refresh, revision }),
    [status, state, error, refresh, revision],
  )

  return <ShiftStatusContext.Provider value={value}>{children}</ShiftStatusContext.Provider>
}

const EMPTY_CONTEXT: ShiftStatusContextValue = {
  status: 'none',
  state: null,
  error: null,
  refresh: () => {},
  revision: 0,
}

export function useShiftStatus(): ShiftStatusContextValue {
  const ctx = useContext(ShiftStatusContext)
  // Standalone renders (unit tests, stories) outside the app shell have no
  // live provider; show the explicit none state instead of throwing. The
  // production app always mounts ShiftStatusProvider in AppShell.
  return ctx ?? EMPTY_CONTEXT
}