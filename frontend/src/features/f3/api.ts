// F3 shared API surface (re-exports) + safe active-shift lookup.
import { fetchShiftState } from '@/features/f3/activeShift'
import {
  receiveDelivery,
  allocateDeliveryReference,
  listStockMovements,
  listCatalog,
  listKrmItems,
  listCategories,
  addProductCategory,
  updateProductCategory,
  addCatalog,
  updateCatalog,
  listPackageComposition,
  addPackageComposition,
  listStockDiscrepancies,
  previewClose,
  closeShift,
  getDeliveryStatus,
  getLegacyDeliveryStatus,
  listDeliveryHistory,
  getDeliveryDetail,
  listInventory,
  canonicalDeliveryPayload,
  deliveryFingerprint,
} from '@/api/client'

export type {
  OpenShiftRequest,
  OpenShiftResponse,
  OpenShiftCount,
  ProductCategoryItem,
  ProductCategoryResponse,
  DeliveryItemInput,
  DeliveryRequest,
  LegacyDeliveryRequest,
  DeliveryResponse,
  DeliveryResponseItem,
  DeliveryReferenceRequest,
  DeliveryReferenceResponse,
  PreviewCloseResponse,
  CloseRequest,
  CloseResponse,
  CatalogItem,
  CatalogResponse,
  KrmItem,
  KrmItemsResponse,
  PackageCompositionItem,
  PackageCompositionResponse,
  StockMovementItem,
  StockMovementResponse,
  StockDiscrepancyItem,
  StockDiscrepancyResponse,
  DeliveryStatusRequest,
  DeliveryStatusResponse,
  DeliveryStatusState,
  LegacyDeliveryStatusRequest,
  LegacyDeliveryStatusResponse,
  LegacyDeliveryStatusState,
  NewDeliveryStatusRequest,
  NewDeliveryStatusResponse,
  DeliveryFingerprintArgs,
  DeliveryHistoryItem,
  DeliveryHistoryResponse,
  DeliveryHistoryDetail,
  InventoryRow,
  InventoryResponse,
} from '@/api/client'

export {
  receiveDelivery,
  allocateDeliveryReference,
  listStockMovements,
  listCatalog,
  listKrmItems,
  listCategories,
  addProductCategory,
  updateProductCategory,
  addCatalog,
  updateCatalog,
  listPackageComposition,
  addPackageComposition,
  listStockDiscrepancies,
  previewClose,
  closeShift,
  getDeliveryStatus,
  getLegacyDeliveryStatus,
  listDeliveryHistory,
  getDeliveryDetail,
  listInventory,
  canonicalDeliveryPayload,
  deliveryFingerprint,
}

export interface ActiveShiftLike {
  id: number
  slot: string
  user: string
}

export { fetchShiftState }
export type { ShiftState, ShiftStateKind } from '@/features/f3/activeShift'

/** @deprecated Gunakan fetchShiftState agar none/own/other/unavailable terbedakan (AUD-10). */
export async function fetchActiveShiftSafe(): Promise<ActiveShiftLike | null> {
  const state = await fetchShiftState()
  return state.kind === 'own' ? state.active : null
}
