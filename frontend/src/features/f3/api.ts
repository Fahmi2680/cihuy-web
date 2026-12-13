// F3 shared API surface (re-exports) + safe active-shift lookup.
import {
  getState,
  receiveDelivery,
  listStockMovements,
  listCatalog,
  addCatalog,
  updateCatalog,
  listPackageComposition,
  addPackageComposition,
  listStockDiscrepancies,
  previewClose,
  closeShift,
} from '@/api/client'

export type {
  OpenShiftRequest,
  OpenShiftResponse,
  DeliveryRequest,
  DeliveryResponse,
  PreviewCloseResponse,
  CloseRequest,
  CloseResponse,
  CatalogItem,
  CatalogResponse,
  PackageCompositionItem,
  PackageCompositionResponse,
  StockMovementItem,
  StockMovementResponse,
  StockDiscrepancyItem,
  StockDiscrepancyResponse,
} from '@/api/client'

export {
  receiveDelivery,
  listStockMovements,
  listCatalog,
  addCatalog,
  updateCatalog,
  listPackageComposition,
  addPackageComposition,
  listStockDiscrepancies,
  previewClose,
  closeShift,
}

export interface ActiveShiftLike {
  id: number
  slot: string
  user: string
}

/** Ambil shift aktif; null bila tidak ada / gagal jaringan (tanpa throw ke UI). */
export async function fetchActiveShiftSafe(): Promise<ActiveShiftLike | null> {
  try {
    const state = await getState()
    if (!state || !state.active) return null
    return { id: state.active.id, slot: state.active.slot, user: state.active.user }
  } catch {
    return null
  }
}
