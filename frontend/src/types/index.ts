/**
 * API response types matching the F1 backend contract.
 * All timestamps are Unix seconds (Asia/Jakarta business timezone on server).
 */

export interface ApiErrorResponse {
  ok: false;
  error: string;
  code?: 'csrf_failed' | 'session_changed' | 'invalid_origin' | 'forbidden' | string;
  retryable?: boolean;
  not_implemented?: boolean;
}

export interface ApiSuccessResponse<T = unknown> {
  ok: true;
  data?: T;
}

export type ApiResponse<T = unknown> = ApiSuccessResponse<T> | ApiErrorResponse;

export interface LoginRequest {
  user: string;
  password: string;
}

export interface LoginResponse {
  ok: true;
  user: string;
  displayName?: string;
  role: 'owner' | 'kasir';
}

export interface SessionResponse {
  ok: true;
  user: string;
  displayName?: string;
  role: 'owner' | 'kasir';
  authenticated: true;
  csrf_token?: string;
  session_guard?: string;
}

export interface CsrfTokenResponse {
  ok: true;
  csrf_token: string;
  session_guard?: string;
  expires_in?: number;
  preauth?: boolean;
}

export interface LogoutResponse {
  ok: true;
}

/**
 * Authenticated user session.
 * Session data comes only from the server via /api/session —
 * never stored in browser-readable storage.
 */
export interface AuthSession {
  user: string;
  displayName?: string;
  role: 'owner' | 'kasir' | null;
  authenticated: boolean;
  loading: boolean;
}

/**
 * Dashboard metrics (read-only, server-authoritative).
 * Values come from /api/session and future read-only endpoints.
 * No mock/hardcoded values in production-facing code.
 */
export interface CashierDashboardState {
  shiftActive: boolean;
  shiftId?: string;
  shiftStart?: string;
  operatorName: string;
  branch: string;
  systemStock: number;
  totalSales: number;
  cashRevenue: number;
  qrisRevenue: number;
  transactionCount: number;
  recentTransactions: Array<{
    code: string;
    time: string;
    item: string;
    method: 'Tunai' | 'QRIS' | 'Kombinasi';
    total: number;
  }>;
  shiftOwnedByAnother: boolean;
  otherOperatorName?: string;
  loading: boolean;
  error: string | null;
}

export interface OwnerDashboardState {
  shiftActive: boolean;
  shiftId?: string;
  operatorName?: string;
  branch: string;
  totalSales: number;
  cashRevenue: number;
  qrisRevenue: number;
  transactionCount: number;
  systemStock: number;
  recentTransactions: Array<{
    code: string;
    operator: string;
    time: string;
    method: string;
    total: number;
  }>;
  unresolvedDiscrepancy: {
    count: number;
    detail: string;
  } | null;
  shiftOwnedByAnother: boolean;
  otherOperatorName?: string;
  loading: boolean;
  error: string | null;
}

/**
 * API error classification for the frontend.
 * (Const object instead of enum due to erasableSyntaxOnly.)
 */
export const ApiErrorType = {
  NETWORK: 'NETWORK',
  BACKEND_UNAVAILABLE: 'BACKEND_UNAVAILABLE',
  UNAUTHENTICATED: 'UNAUTHENTICATED',
  EXPIRED_OR_REVOKED: 'EXPIRED_OR_REVOKED',
  FORBIDDEN: 'FORBIDDEN',
  CSRF_FAILED: 'CSRF_FAILED',
  SESSION_CHANGED: 'SESSION_CHANGED',
  INVALID_CREDENTIALS: 'INVALID_CREDENTIALS',
  RATE_LIMITED: 'RATE_LIMITED',
  INVALID_ORIGIN: 'INVALID_ORIGIN',
  UNKNOWN: 'UNKNOWN',
} as const;

export type ApiErrorType = typeof ApiErrorType[keyof typeof ApiErrorType];

export interface ClassifiedApiError {
  type: ApiErrorType;
  message: string;
  status: number;
  retryable: boolean;
  code?: string;
  rejection?: SaleRejection;
  detail?: unknown;
}

/** Rupiah adalah satuan bulat. Pemformatan tidak boleh membulatkan data yang rusak. */
export function formatCurrency(amount: number): string {
  if (!Number.isSafeInteger(amount)) throw new RangeError('Nominal harus berupa bilangan bulat yang aman.')
  return `${amount < 0 ? '-' : ''}Rp${Math.abs(amount).toLocaleString('id-ID')}`
}

export function parseCurrency(raw: string): number | null {
  const match = /^(-?)(?:Rp)?(0|[1-9]\d*|[1-9]\d{0,2}(?:\.\d{3})+)$/.exec(raw.trim())
  if (!match) return null
  const n = Number(match[1] + match[2].replace(/\./g, ''))
  return Number.isSafeInteger(n) ? n : null
}

export function parseStockQuantity(raw: string): number | null {
  const s = raw.trim()
  if (!/^(0|[1-9]\d*)$/.test(s)) return null
  const n = Number(s)
  return Number.isSafeInteger(n) ? n : null
}

export type PeriodOption = 'today' | 'yesterday' | 'last7days' | 'thismonth'

export type SalePaymentMethod = 'Tunai' | 'QRIS' | 'Kombinasi'

export interface SaleItemInput {
  catalog_id: number
  qty: number
}

export interface SaleRequest {
  key: string
  shift: number
  items: SaleItemInput[]
  payment_method: SalePaymentMethod
  cash_amount: number
  qr_amount: number
  received: number
  confirmed: boolean
  expected_total: number
  qr_photo_ref?: string | null
}

export interface SaleItemResult {
  catalog_id: number
  name: string
  unit: string
  stock_mode: string
  quantity: number
  unit_price: number
  subtotal: number
}

export interface SaleResult {
  id: string
  shift_id: number
  seller: string
  created: string
  payment_method: SalePaymentMethod
  cash_amount: number
  qr_amount: number
  received: number
  change_due: number
  subtotal: number
  total: number
  status: string
  items: SaleItemResult[]
}

export interface SaleResponse {
  ok: true
  duplicate: boolean
  sale: SaleResult
}

export interface SaleRejection {
  idempotency_key: string
  fingerprint: string
  owner: string
  rejection_status: string
  error_code: string
  rejected_at: string
}

export interface SaleStatusResponse {
  ok: true
  state: 'recorded' | 'conflict' | 'not_recorded' | 'definitive_rejection'
  duplicate?: boolean
  sale?: SaleResult
  stored_fingerprint?: string
  fingerprint?: string
  rejection?: SaleRejection
};
