// Helper: status shift aktif eksplisit dari /api/state (AUD-10).
// Membedakan none / own / other / unavailable; gagal jaringan TIDAK
// disamakan dengan "tidak ada shift".
import { getState } from '@/api/client'

export interface ActiveShift {
  id: number
  slot: string
  user: string
}

export type ShiftStateKind = 'none' | 'own' | 'other' | 'unavailable'

export interface ShiftState {
  kind: ShiftStateKind
  active: ActiveShift | null
}

export async function fetchShiftState(): Promise<ShiftState> {
  let state
  try {
    state = await getState()
  } catch {
    return { kind: 'unavailable', active: null }
  }
  if (!state) return { kind: 'unavailable', active: null }
  if (state.shift_state) {
    return {
      kind: state.shift_state,
      active: state.shift_state === 'own' && state.active ? state.active : null,
    }
  }
  if (!state.active) {
    return { kind: state.busy ? 'other' : 'none', active: null }
  }
  // Legacy fallback without shift_state: ownership cannot be proven here,
  // so expose the active shift only as "other" (fail closed for mutations).
  return { kind: 'other', active: null }
}

export async function fetchActiveShift(): Promise<ActiveShift | null> {
  const state = await fetchShiftState()
  return state.kind === 'own' ? state.active : null
}
