// Defense-in-depth for F4 recovery. HTTP status alone must never decide that a
// pending sale is definitively rejected: the rejection metadata has to match the
// exact key, fingerprint and owner stored in the pending journal.
import { isApiError } from '@/api/client'
import type { ClassifiedApiError, SaleRejection, SaleStatusResponse } from '@/types/index'
import type { PendingSaleRecord } from '@/features/f4/pendingSale'

export function matchingRejection(
  error: unknown,
  key: string,
  fingerprint: string,
  owner: string,
): SaleRejection | null {
  if (!isApiError(error)) return null
  const candidate = (error as ClassifiedApiError).rejection
  if (!candidate) return null
  if (candidate.idempotency_key !== key) return null
  if (candidate.fingerprint !== fingerprint) return null
  if (candidate.owner !== owner) return null
  if (candidate.rejection_status !== 'definitive_rejection') return null
  return candidate
}

export function validStatusRejection(
  result: SaleStatusResponse,
  record: Pick<PendingSaleRecord, 'key' | 'fingerprint' | 'owner'>,
): SaleRejection | null {
  if (result.state !== 'definitive_rejection') return null
  const candidate = result.rejection
  if (!candidate) return null
  if (candidate.idempotency_key !== record.key) return null
  if (candidate.fingerprint !== record.fingerprint) return null
  if (candidate.owner !== record.owner) return null
  if (candidate.rejection_status !== 'definitive_rejection') return null
  return candidate
}