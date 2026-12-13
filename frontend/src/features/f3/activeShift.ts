// Helper: ambil shift aktif (server-authoritative via /api/state).
import { getState } from '@/api/client'

export interface ActiveShift {
  id: number
  slot: string
  user: string
}

export async function fetchActiveShift(): Promise<ActiveShift | null> {
  const state = await getState()
  if (!state || !state.active) return null
  return { id: state.active.id, slot: state.active.slot, user: state.active.user }
}
