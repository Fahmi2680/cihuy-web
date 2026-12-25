/** Same-origin cookie authentication. One guarded CSRF refresh/retry only. */
import type { ClassifiedApiError, LoginResponse, LogoutResponse, SaleRejection, SaleRequest, SaleResponse, SaleStatusResponse, SessionResponse } from '@/types/index'
import { ApiErrorType } from '@/types/index'

const API_BASE = '/api'
const REQUEST_TIMEOUT_MS = 10_000

/**
 * CSRF token bound to the current authenticated session. Null before login / after logout.
 * `sessionGuard` is an opaque, non-authenticating tag for that same session;
 * it is never the session cookie or a digest of it.
 */
let sessionCsrfToken: string | null = null
let sessionGuard: string | null = null
/** Incremented whenever local auth identity is replaced/cleared. */
let authGeneration = 0

interface SessionBinding {
  csrfToken: string
  sessionGuard: string | null
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function isApiError(value: unknown): value is ClassifiedApiError {
  return record(value) && Object.values(ApiErrorType).some(type => type === value.type)
    && typeof value.status === 'number' && typeof value.message === 'string' && typeof value.retryable === 'boolean'
}

export function classifyApiError(status: number, body: unknown): ClassifiedApiError {
  const detail = record(body) && typeof body.error === 'string' ? body.error : ''
  const code = record(body) && typeof body.code === 'string' ? body.code : ''
  const serverRetryable = record(body) && typeof body.retryable === 'boolean' ? body.retryable : undefined
  if (!status || status >= 500 && status !== 501) return { type: 'BACKEND_UNAVAILABLE', message: 'Server tidak dapat dijangkau', retryable: true, status }
  if (status === 401) {
    if (code === 'bootstrap_stale') {
      return {
        type: 'UNAUTHENTICATED',
        message: 'Sesi lama tidak berlaku; silakan masuk lagi',
        retryable: false,
        status,
        code,
      }
    }
    return { type: 'UNAUTHENTICATED', message: 'Sesi tidak berlaku', retryable: false, status }
  }
  if (status === 403) {
    if (code === 'csrf_failed') {
      return {
        type: 'CSRF_FAILED', message: 'CSRF token tidak valid',
        retryable: serverRetryable ?? true, status, code,
      }
    }
    if (code === 'session_changed') {
      return {
        type: 'SESSION_CHANGED', message: 'Sesi berubah; muat ulang sesi',
        retryable: false, status, code,
      }
    }
    if (code === 'invalid_origin' || (!code && /origin/i.test(detail))) {
      return {
        type: 'INVALID_ORIGIN', message: 'Akses ditolak',
        retryable: false, status, ...(code ? { code } : {}),
      }
    }
    return {
      type: 'FORBIDDEN', message: 'Akses ditolak',
      retryable: false, status, ...(code ? { code } : {}),
    }
  }
  if (status === 429) return { type: 'RATE_LIMITED', message: 'Terlalu banyak percobaan masuk. Coba lagi nanti.', retryable: true, status }
  return { type: 'UNKNOWN', message: detail || `HTTP ${status}`, retryable: false, status }
}

function malformed(status: number) {
  return classifyApiError(status, { error: 'Respons server tidak valid' })
}

function saleErrorMetadata(body: unknown): { rejection?: SaleRejection; detail?: unknown } {
  if (!record(body)) return {}
  const rejection = record(body.rejection) ? (body.rejection as unknown as SaleRejection) : undefined
  const detail = record(body.detail) ? body.detail : undefined
  return {
    ...(rejection ? { rejection } : {}),
    ...(detail ? { detail } : {}),
  }
}

function staleBinding(): ClassifiedApiError {
  return {
    type: 'SESSION_CHANGED', message: 'Sesi berubah; muat ulang sesi',
    retryable: false, status: 403, code: 'session_changed',
  }
}

function adoptSessionBinding(binding: SessionBinding, generation: number): boolean {
  if (generation !== authGeneration) return false
  sessionCsrfToken = binding.csrfToken
  sessionGuard = binding.sessionGuard
  return true
}

async function fetchSessionBinding(
  generation: number,
  expectedGuard: string | null,
): Promise<SessionBinding | null> {
  if (generation !== authGeneration) return null
  const { body, status } = await request('/csrf-token', {
    headers: expectedGuard ? { 'X-Session-Guard': expectedGuard } : {},
  })
  if (generation !== authGeneration) return null
  if (typeof body.csrf_token !== 'string' || !body.csrf_token.trim()) throw malformed(status)
  const responseGuard = typeof body.session_guard === 'string' && body.session_guard.trim()
    ? body.session_guard
    : null
  // A new-contract server must return the guard once a retry binds to one.
  // Token-only legacy fixtures remain usable for a first attempt only.
  if (expectedGuard && !responseGuard) throw malformed(status)
  return { csrfToken: body.csrf_token, sessionGuard: responseGuard }
}

/** Read exactly once. Timeout covers headers and body; never follow a redirect with credentials. */
async function request(path: string, init: RequestInit = {}) {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init, mode: 'same-origin', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
      headers: { Accept: 'application/json', ...init.headers }, signal: controller.signal,
    })
    const text = await response.text()
    let body: unknown
    try { body = JSON.parse(text) } catch { body = null }
    if (!response.ok) {
      const error = classifyApiError(response.status, body)
      const metadata = saleErrorMetadata(body)
      if (path === '/login' && response.status === 401) {
        const stale = body && record(body) && body.code === 'bootstrap_stale'
        throw stale
          ? { ...error, ...metadata, type: 'UNAUTHENTICATED', message: 'Sesi lama tidak berlaku; silakan masuk lagi.' }
          : { ...error, ...metadata, type: 'INVALID_CREDENTIALS', message: 'Username atau kata sandi tidak sesuai.' }
      }
      throw { ...error, ...metadata }
    }
    if (!record(body) || body.ok !== true) throw malformed(response.status)
    return { body, status: response.status }
  } catch (error) {
    if (isApiError(error)) throw error
    throw classifyApiError(0, null)
  } finally { clearTimeout(timeout) }
}

function identity(body: Record<string, unknown>, status: number): LoginResponse {
  if (body.ok !== true || typeof body.user !== 'string' || !body.user.trim() || (body.role !== 'owner' && body.role !== 'kasir')) throw malformed(status)
  const displayName = typeof body.display_name === 'string' && body.display_name.trim() ? body.display_name : typeof body.displayName === 'string' && body.displayName.trim() ? body.displayName : undefined
  return { ok: true, user: body.user, role: body.role, ...(displayName ? { displayName } : {}) }
}

// Pre-auth login always spends a fresh pre-auth CSRF token.
// Authenticated POSTs reuse one session binding. Refresh/retry happens
// exactly once only for an explicit server `csrf_failed` response that was
// rejected before the handler/mutation, in the same auth generation and
// with the same opaque session guard.
async function post(path: string, payload: unknown, options: { freshCsrf?: boolean } = {}) {
  const generationAtStart = authGeneration
  const fresh = Boolean(options.freshCsrf)
  let initialBinding: SessionBinding | null = null

  if (!fresh) {
    if (sessionCsrfToken) {
      initialBinding = { csrfToken: sessionCsrfToken, sessionGuard }
    } else {
      const expectedGuard = sessionGuard
      const fetched = await fetchSessionBinding(generationAtStart, expectedGuard)
      if (!fetched) throw staleBinding()
      if (expectedGuard && fetched.sessionGuard !== expectedGuard) throw staleBinding()
      if (!adoptSessionBinding(fetched, generationAtStart)) throw staleBinding()
      initialBinding = fetched
    }
  }

  let token: string
  let guard: string | null
  if (fresh) {
    const { body, status } = await request('/csrf-token')
    if (typeof body.csrf_token !== 'string' || !body.csrf_token.trim()) throw malformed(status)
    token = body.csrf_token
    guard = typeof body.session_guard === 'string' && body.session_guard.trim()
      ? body.session_guard
      : null
  } else {
    token = initialBinding!.csrfToken
    guard = initialBinding!.sessionGuard
  }

  const attempt = async (t: string, g: string | null) => request(path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': t,
      ...(g ? { 'X-Session-Guard': g } : {}),
    },
    body: JSON.stringify(payload),
  })

  try {
    return await attempt(token, guard)
  } catch (error) {
    if (!fresh && isApiError(error) && error.type === 'UNAUTHENTICATED') {
      if (generationAtStart === authGeneration) clearAuthState()
      throw error
    }
    const confirmedCsrf = isApiError(error)
      && error.status === 403
      && error.type === 'CSRF_FAILED'
      && error.code === 'csrf_failed'
      && error.retryable === true
      && !fresh
      && guard !== null
      && generationAtStart === authGeneration
      && sessionCsrfToken === token
      && sessionGuard === guard
    if (!confirmedCsrf) throw error

    let nextBinding: SessionBinding | null
    try {
      nextBinding = await fetchSessionBinding(generationAtStart, guard)
    } catch (refreshError) {
      if (isApiError(refreshError)
        && refreshError.type === 'SESSION_CHANGED'
        && refreshError.code === 'session_changed') {
        throw refreshError
      }
      // Network/malformed refresh failures are not converted into a retry.
      // Preserve the original pre-mutation CSRF classification.
      throw error
    }
    if (!nextBinding) throw error
    if (!adoptSessionBinding(nextBinding, generationAtStart)) throw error
    if (!nextBinding.csrfToken || nextBinding.csrfToken === token) throw error
    if (nextBinding.sessionGuard !== guard) throw error
    return attempt(nextBinding.csrfToken, nextBinding.sessionGuard)
  }
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  let lastError: unknown = null
  for (let attempt = 0; attempt < 2; attempt += 1) {
    const generationAtStart = authGeneration
    try {
      const { body, status } = await post('/login', { user: username, password }, { freshCsrf: true })
      // A server-established identity supersedes every in-flight old binding.
      clearAuthState()
      return identity(body, status)
    } catch (error) {
      lastError = error
      if (isApiError(error)
        && error.status === 401
        && error.code === 'bootstrap_stale'
        && generationAtStart === authGeneration) {
        // Stale session cookie on /api/login: re-bootstrap anonymously and
        // retry the same credentials once. No mutation is ever retried here.
        clearAuthState()
        continue
      }
      throw error
    }
  }
  throw lastError
}

export async function getSession(csrfToken?: string): Promise<SessionResponse | null> {
  const generationAtStart = authGeneration
  const headers: Record<string, string> = { Accept: 'application/json', ...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {}) }
  const { body, status } = await request('/session', { headers })
  const result: SessionResponse = {
    ...identity(body, status),
    authenticated: true,
    csrf_token: typeof body.csrf_token === 'string' ? body.csrf_token : undefined,
    session_guard: typeof body.session_guard === 'string' ? body.session_guard : undefined,
  }
  if (typeof body.csrf_token === 'string' && body.csrf_token.trim()
    && typeof body.session_guard === 'string' && body.session_guard.trim()) {
    adoptSessionBinding(
      { csrfToken: body.csrf_token, sessionGuard: body.session_guard },
      generationAtStart,
    )
  }
  return result
}

export async function logout(): Promise<LogoutResponse> {
  await post('/logout', {})
  clearAuthState()
  return { ok: true }
}

/** Clear the remembered binding and invalidate in-flight refreshes. */
export function clearAuthState(): void {
  authGeneration += 1
  sessionCsrfToken = null
  sessionGuard = null
}

/**
 * Refresh the session binding. Returns whether a binding was adopted and
 * keeps the previous binding on failure; mutation retry never uses a
 * failed refresh as a reason to retry.
 */
export async function refreshSessionCsrfToken(): Promise<boolean> {
  const generationAtStart = authGeneration
  try {
    const binding = await fetchSessionBinding(generationAtStart, sessionGuard)
    if (!binding) return false
    if (sessionGuard && binding.sessionGuard !== sessionGuard) return false
    return adoptSessionBinding(binding, generationAtStart)
  } catch {
    return false
  }
}

/** Read session without side effects; throws on 401/403 so callers can classify. */
export async function apiGetSession(csrfToken?: string): Promise<SessionResponse | null> {
  return getSession(csrfToken)
}

async function dashboardResponse<T>(result: ReturnType<typeof request>): Promise<T | null> {
  try { return (await result).body as T } catch (error) {
    if (isApiError(error) && error.type === 'UNAUTHENTICATED') return null
    throw error
  }
}

export function apiGet<T = unknown>(path: string): Promise<T | null> {
  return dashboardResponse<T>(request(path))
}

export function apiPost<T = unknown>(path: string, body: unknown): Promise<T | null> {
  return dashboardResponse<T>(post(path, body))
}

/**
 * Read-only dashboard state: POST /api/state.
 * Returns current stock, branch, active shift status, and recent history.
 * Read-only — no business mutations.
 */
export interface ActiveShiftReport {
  branch: string
  period?: string | null
  date?: string | null
  shift_id: number
  count: number
  total: number
  tunai: number
    qr: number
    // Top-level: item name -> total quantity.
    items: Record<string, number>
    recent_transactions: Array<{
      id: string
      shift_id: number
      seller: string
      created: string
      payment_method: 'Tunai' | 'QRIS' | 'Kombinasi'
      cash_amount: number
      qr_amount: number
      total: number
      // Recent transaction: display string, e.g. "Name x1; Name x2".
      items: string
    }>
  }

export interface StateResponse {
  ok: true
  supports_delivery: boolean
  branch: string
  stock: number
  role: 'owner' | 'kasir'
  active: { id: number; slot: string; user: string } | null
  busy: boolean
  shift_state?: 'none' | 'own' | 'other' | 'unavailable'
  discrepancy_count?: number | null
  history: Array<{
    id: number
    slot: string
    cash_sales: number
    qr_sales: number
    phys_diff: number
    cash_diff: number
    cash_diff_reason?: string | null
  }>
  active_shift_report?: ActiveShiftReport | null
}

export async function getState(): Promise<StateResponse | null> {
  return apiPost<StateResponse>('/state', {})
}

/**
 * Read-only reporting: POST /api/report.
 * Owner-only. Returns sales report for a period.
 * Read-only — no business mutations.
 */
export interface ReportResponse {
  ok: true
  report: {
    branch: string
    period: string
    tunai: number
    qr: number
    total: number
    count: number
  }
}

export interface ReportRequest {
  period?: string
  branch_id?: string
}

export async function getReport(
  request: ReportRequest = {}
): Promise<ReportResponse | null> {
  return apiPost<ReportResponse>('/report', request)
}

// ---------------------------------------------------------------------------
// F6: read-only history, reports, QRIS reconciliation, QRIS evidence, backup.
// ---------------------------------------------------------------------------

export interface HistorySaleItem {
  catalog_id: number
  quantity: number
  historical_price: number
  subtotal: number
  historical_name: string
  unit?: string
  stock_mode?: string
}

export interface HistorySale {
  sale_id: string
  duty_id: number
  operator: string
  created_at: string
  payment_method: 'Tunai' | 'QRIS' | 'Kombinasi'
  cash_amount: number
  qr_amount: number
  status: 'aktif' | 'batal'
  duty_user: string
  shift_slot: string
  item_count: number
  total_qty: number
  refund_total: number
  correction_count: number
  evidence_count: number
  total: number
  net_total: number
}

export interface HistoryResponse {
  ok: true
  items: HistorySale[]
  total: number
  limit: number
  offset: number
  scope: 'owner' | 'kasir'
}

export interface CorrectionDetailItem {
  item_id: number
  sale_id: string | null
  catalog_id: number
  catalog_name: string | null
  qty: number
  refund_method: 'Tunai' | 'Penyesuaian stok'
  refund_amount: number
  stock_movement_id: number | null
  direction: 'masuk' | 'keluar' | null
}

export interface CorrectionDetail {
  correction_id: number
  reference_type: 'sale' | 'stock_movement'
  reference_id: string
  reason: string
  actor: string
  time: string
  refund_method: 'Tunai' | 'Penyesuaian stok'
  refund_amount: number
  items: CorrectionDetailItem[]
}

export interface TransactionDetailResponse {
  ok: true
  sale: Record<string, unknown>
  items: HistorySaleItem[]
  stock_movements: Array<Record<string, unknown>>
  corrections: CorrectionDetail[]
  evidence: Record<string, unknown> | null
  totals: { gross: number; refund_total: number; net: number; correction_count: number }
}

export interface ShiftHistoryItem {
  id: number
  user: string
  slot: string
  opened_at: string
  closed_at: string | null
  sys_close: number | null
  phys_close: number | null
  sys_open: number
  phys_open: number
  float_cash: number
  sale_count: number
  cash_sales: number
  qr_sales: number
  refund_total: number
  gross_sales: number
  is_open: boolean
  net_sales: number
}

export interface ShiftHistoryResponse {
  ok: true
  items: ShiftHistoryItem[]
  total: number
  limit: number
  offset: number
}

export interface ReportItem {
  catalog_id: number
  historical_name: string
  quantity: number
  subtotal: number
}

export interface ReportStock {
  catalog_id: number
  name: string
  unit: string
  stock_mode: string
  is_internal: boolean
  is_active: boolean
  book_stock: number
  pending_delta: number
  projected_physical: number
  safe_available: number
  case_status: string | null
  case_version: number | null
}

export interface ReportRefund {
  correction_id: number
  occurred_at: string
  reference_type: 'sale' | 'stock_movement'
  reference_id: string
  sale_id: string | null
  catalog_id: number
  catalog_name: string | null
  qty: number
  refund_amount: number
  refund_method: 'Tunai' | 'Penyesuaian stok'
  reason: string
  actor: string
}

export interface ReportTimelinePoint {
  key: string
  label: string
  gross: number
  refund: number
  net: number
  tunai: number
  qr: number
  transactions: number
}

export interface ReportTopProduct {
  catalog_id: number
  name: string
  quantity: number
  subtotal: number
}

export interface ReportChartsData {
  timezone: string
  granularity: 'hour' | 'day'
  timeline: ReportTimelinePoint[]
  payment_composition: { tunai: number; qr: number; total: number }
  gross_vs_net: { gross: number; net: number }
  top_products: ReportTopProduct[]
  top_products_basis: string
}

export interface F6Report {
  branch_id: string
  date: string | null
  period: string
  shift_id: number | null
  gross_sales: number
  tunai: number
  qr: number
  refund_total: number
  net_sales: number
  total: number
  transaction_count: number
  item_count: number
  correction_count: number
  stock_adjustment_units: number
  pending_discrepancy_count: number
  items: ReportItem[]
  stock: ReportStock[]
  refunds: ReportRefund[]
  stock_adjustments: ReportRefund[]
  charts?: ReportChartsData
  payment_methods: Record<string, { count: number; tunai: number; qr: number; total: number }>
  attribution_policy: string
  generated_at: string
}

export interface ReportF6Response {
  ok: true
  report: F6Report
}

export interface QrisReconciliation {
  id: number
  branch_id: string
  period: string
  pos_qr_total: number
  merchant_qr_total: number
  difference: number
  note: string | null
  created_by: string
  created_at: string
  updated_by: string
  updated_at: string
  review_status: 'sesuai' | 'perlu_peninjauan'
}

export interface QrisReconciliationResponse {
  ok: true
  items: QrisReconciliation[]
  total: number
  limit: number
  offset: number
}

export interface QrisEvent {
  id: number
  reconciliation_id: number
  action: 'add' | 'update'
  actor: string
  event_at: string
  pos_qr_total: number
  merchant_qr_total: number
  difference: number
  note: string | null
  period: string
}

export interface QrisEventsResponse {
  ok: true
  items: QrisEvent[]
  total: number
  limit: number
  offset: number
}

export interface QrisSaveResponse {
  ok: true
  reconciliation_id: number
  period: string
  pos_qr_total: number
  merchant_qr_total: number
  difference: number
  review_status: 'sesuai' | 'perlu_peninjauan'
  sale_count: number
  note: string | null
  action: 'add' | 'update'
  updated_at: string
}

export interface PhotoUploadResponse {
  ok: true
  sale_id: string
  photo_ref: string
  original_name: string
  content_type: string
  size_bytes: number
  sha256: string
  uploaded_by: string
  uploaded_at: string
  review_status: 'menunggu' | 'disetujui' | 'ditolak'
  download_url: string
}

export interface BackupManifest {
  backup_id: string
  created_at: string
  created_by: string
  source_database: string
  backup_path: string
  photos_path: string
  photos_copied: number
  schema_version: number
  integrity_check: string
  foreign_key_check: string
  counts: Record<string, number>
  sha256: string
  size_bytes: number
  manifest_path?: string
}

export interface BackupListResponse {
  ok: true
  items: BackupManifest[]
  total: number
}

export interface BackupVerifyResponse {
  ok: true
  backup: BackupManifest & { integrity_check: string; foreign_key_check: string; counts: Record<string, number> }
  manifest: BackupManifest | null
}

export interface BackupRestoreResponse {
  ok: true
  target_path: string
  backup_path: string
  schema_version: number
  counts: Record<string, number>
  integrity_check: string
  foreign_key_check: string
  smoke_ok: boolean
}

export function getHistory(
  body: { action?: 'list' | 'detail'; date?: string; period?: string; shift_id?: number; operator?: string; payment_method?: string; status?: string; limit?: number; offset?: number; sale_key?: string },
): Promise<HistoryResponse | null> {
  return apiPost<HistoryResponse>('/history', body)
}

export function getTransactionDetail(saleKey: string): Promise<TransactionDetailResponse | null> {
  return apiPost<TransactionDetailResponse>('/transaction-detail', { sale_key: saleKey })
}

export function getShiftHistory(
  body: { date?: string; period?: string; shift_id?: number; operator?: string; slot?: string; status?: 'open' | 'closed'; limit?: number; offset?: number },
): Promise<ShiftHistoryResponse | null> {
  return apiPost<ShiftHistoryResponse>('/shift-history', body)
}

export function getReportF6(
  body: { date?: string; period?: string; shift_id?: number; branch_id?: string; date_from?: string; date_to?: string },
): Promise<ReportF6Response | null> {
  return apiPost<ReportF6Response>('/report', { ...body, format: 'f6' })
}

export function getQrisReconciliation(
  body: { action?: 'list' | 'events'; period?: string; reconciliation_id?: number; limit?: number; offset?: number },
): Promise<QrisReconciliationResponse | QrisEventsResponse | null> {
  return apiPost<QrisReconciliationResponse | QrisEventsResponse>('/qr-reconciliation', body)
}

export function saveQrisReconciliation(
  body: { period: string; merchant_qr_total: number; note?: string },
): Promise<QrisSaveResponse | null> {
  return apiPost<QrisSaveResponse>('/qr-reconciliation', { action: 'add', ...body })
}

export async function uploadPhoto(saleKey: string, file: File): Promise<PhotoUploadResponse | null> {
  const session = await getSession()
  const form = new FormData()
  form.append('sale_key', saleKey)
  form.append('file', file)
  const response = await fetch('/api/photo-upload', {
    method: 'POST',
    credentials: 'same-origin',
    headers: session?.csrf_token ? { 'X-CSRF-Token': session.csrf_token } : {},
    body: form,
  })
  const body = (await response.json().catch(() => null)) as PhotoUploadResponse | { ok?: false; error?: string } | null
  if (!response.ok || !body || body.ok !== true) return null
  return body
}

export interface ProductPhotoUploadResponse {
  ok: true
  catalog_id: number
  photo_ref: string
  replaced_photo_ref: string | null
  original_name: string | null
  content_type: string
  size_bytes: number
  sha256: string
  download_url: string
}

export interface ProductPhotoDeleteResponse {
  ok: true
  catalog_id: number
  photo_ref: string | null
  deleted: boolean
  deleted_photo_ref: string | null
}

export async function uploadProductPhoto(catalogId: number, file: File, replace: boolean): Promise<ProductPhotoUploadResponse> {
  const session = await getSession()
  if (!session) throw new Error('Sesi tidak berlaku. Silakan masuk kembali.')
  const form = new FormData()
  form.append('catalog_id', String(catalogId))
  form.append('photo', file)
  if (replace) form.append('replace', 'true')
  const response = await fetch('/api/catalog-photo-upload', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'X-CSRF-Token': session.csrf_token },
    body: form,
  })
  const body = (await response.json().catch(() => null)) as ProductPhotoUploadResponse | { ok?: false; error?: string } | null
  if (!response.ok || !body || body.ok !== true) {
    throw new Error(body && 'error' in body && body.error ? body.error : 'Upload foto gagal.')
  }
  return body
}

export async function deleteProductPhoto(catalogId: number): Promise<ProductPhotoDeleteResponse> {
  const session = await getSession()
  if (!session) throw new Error('Sesi tidak berlaku. Silakan masuk kembali.')
  const response = await fetch('/api/catalog-photo-delete', {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': session.csrf_token,
    },
    body: JSON.stringify({ catalog_id: catalogId }),
  })
  const body = (await response.json().catch(() => null)) as ProductPhotoDeleteResponse | { ok?: false; error?: string } | null
  if (!response.ok || !body || body.ok !== true) {
    throw new Error(body && 'error' in body && body.error ? body.error : 'Hapus foto gagal.')
  }
  return body
}

export interface ReportExportFilter {
  date?: string
  period?: string
  shift_id?: number
}

export async function exportReportPdf(filters: ReportExportFilter): Promise<void> {
  const session = await getSession()
  if (!session) throw new Error('Sesi tidak berlaku. Silakan masuk kembali.')
  const response = await fetch('/api/report-export-pdf', {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': session.csrf_token,
      Accept: 'application/pdf',
    },
    body: JSON.stringify(filters),
  })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: string } | null
    throw new Error(body?.error ?? 'Ekspor PDF gagal.')
  }
  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const match = /filename="?([^";]+)"?/.exec(disposition)
  const filename = match?.[1] ?? 'laporan-keuangan-plaju.pdf'
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}

export function getBackupList(): Promise<BackupListResponse | null> {
  return apiPost<BackupListResponse>('/backup', { action: 'list' })
}

export function createBackup(): Promise<{ ok: true; backup: BackupManifest } | null> {
  return apiPost<{ ok: true; backup: BackupManifest }>('/backup', { action: 'create' })
}

export function verifyBackup(backupPath: string): Promise<BackupVerifyResponse | null> {
  return apiPost<BackupVerifyResponse>('/backup', { action: 'verify', backup_path: backupPath })
}

export function restoreBackup(backupPath: string, targetPath: string): Promise<BackupRestoreResponse | null> {
  return apiPost<BackupRestoreResponse>('/backup', { action: 'restore', backup_path: backupPath, target_path: targetPath })
}

// ---------------------------------------------------------------------------
// F3: Shift, delivery, closing, catalog, inventory (server-authoritative).
// ---------------------------------------------------------------------------

export interface OpenShiftCount { catalog_id: number; physical_quantity: number }
export interface OpenShiftRequest {
  slot: 'Pagi' | 'Sore'
  incoming: number
  /** Alias kompatibilitas hitungan ID 5; bila dikirim harus sama dengan inventory_counts ID 5. */
  physical?: number | null
  inventory_counts: OpenShiftCount[]
  float_cash: number
}
export interface OpenShiftResponse { ok: true; stock: number }

export interface DeliveryItemInput { catalog_id: number; quantity: number }
export interface DeliveryRequest {
  shift: number
  ref: string
  operation_id: string
  items: DeliveryItemInput[]
  source?: string | null
  note?: string | null
}
/** Payload pending pra-F3-EXT yang masih dapat terbaca saat recovery (plan §3.4). */
export interface LegacyDeliveryRequest { shift: number; qty: number; ref: string; operation_id?: string }
export interface DeliveryResponseItem { catalog_id: number; quantity: number; system_quantity: number }
export interface DeliveryResponse { ok: true; ref?: string; stock: number; duplicate?: boolean; items?: DeliveryResponseItem[] }
export interface DeliveryReferenceRequest { operation_id: string; shift?: number }
export interface DeliveryReferenceResponse {
  ok: true
  ref: string
  business_date: string
  seq: number
  operation_id: string
  reused?: boolean
  refreshed?: boolean
  consumed?: boolean
}

export interface PreviewCloseInventory {
  catalog_id: number
  name?: string
  unit: string
  system_quantity: number
  book_stock: number
  pending_delta: number
  projected_physical: number
  safe_available: number
}
export interface PreviewCloseResponse {
  ok: true
  shift?: number
  expected: number
  cash_sales: number
  qr_sales: number
  float_cash: number
  expenses: number
  stock: number
  inventory?: PreviewCloseInventory[]
}
export interface CloseInventoryCount {
  catalog_id: number
  physical_quantity: number
}
export interface PreviewInventorySnapshot {
  catalog_id: number
  system_quantity: number
}
export interface CloseRequest {
  shift: number
  physical: number
  expenses: number
  deposit: number
  idempotency_key?: string
  reason?: string
  preview_expected: number
  preview_stock: number
  inventory_counts?: CloseInventoryCount[]
  preview_inventory?: PreviewInventorySnapshot[]
}
export interface CloseInventoryDiff {
  catalog_id: number
  name: string
  unit: string
  system_quantity: number
  physical_quantity: number
  difference: number
}
export interface CloseResponse {
  ok: true
  expected: number
  cash_diff: number
  phys_diff: number
  inventory_diffs?: CloseInventoryDiff[]
}

export interface CatalogItem {
  id: number
  name: string
  price: number
  type: string
  unit: string
  branch_id: string
  is_active: number
  photo_ref?: string | null
  category_id?: number | null
  category_name?: string | null
  stock_mode?: string | null
  is_internal?: number
  can_sell?: boolean
}
export interface CatalogResponse { ok: true; catalog: CatalogItem[] }

/** Picker penerimaan KRM (action=delivery-items): hanya produk independent. */
export interface KrmItem {
  id: number
  name: string
  unit: string
  stock_mode: string
  is_internal: number
}
export interface KrmItemsResponse { ok: true; catalog: KrmItem[] }

export interface PackageCompositionItem {
  package_id: number
  component_id: number
  component_name: string
  quantity: number
}
export interface PackageCompositionResponse { ok: true; package_composition: PackageCompositionItem[] }

export interface StockMovementItem {
  id: number
  branch_id: string
  catalog_id: number
  type: string
  quantity: number
  time: string
  actor: string
  reference_id?: string
  reason?: string
}
export interface StockMovementResponse { ok: true; stock_movement: StockMovementItem[] }

export interface StockDiscrepancyItem {
  id: number
  duty_id: number
  catalog_id: number | null
  catalog_name?: string | null
  catalog_unit?: string | null
  duty_user?: string | null
  duty_slot?: string | null
  sys_stock_at_audit: number
  phys_stock_at_audit: number
  diff: number
  reason?: string
  reporter: string
  reported_at: string
  check_status: string
  idempotency_key?: string
  book_stock: number
  projected_physical: number
  pending_delta: number
  safe_available: number
  anchor_physical: number
  anchor_book_stock: number
  case_version: number
  counted_system: number | null
  counted_physical: number | null
  resolved_by?: string | null
  resolved_at?: string | null
  resolution_reason?: string | null
  superseded_by_id?: number | null
  event_count?: number
}
export interface StockDiscrepancyResponse { ok: true; discrepancies: StockDiscrepancyItem[]; pending_count?: number; total_count?: number; limit?: number }
export interface DiscrepancyEvent {
  id: number
  discrepancy_id: number
  event: string
  actor: string
  event_at: string
  case_version: number
  book_snapshot: number
  projected_snapshot: number
  pending_delta: number
  physical_snapshot: number | null
  note: string | null
  correction_ref_id: string | null
}
export interface DiscrepancyDetailResponse {
  ok: true
  discrepancy: StockDiscrepancyItem
  catalog: {
    id: number
    name: string
    unit: string
    stock_mode: string
    is_internal: number
    is_active: number
  } | null
  duty: {
    id: number
    user: string
    slot: string
    opened: string | null
    closed: string | null
    sys_open: number
    phys_open: number
    sys_close: number
    phys_close: number
  } | null
  inventory_count: Record<string, unknown> | null
  events: DiscrepancyEvent[]
}
export interface DiscrepancyActionResponse {
  ok: true
  discrepancy: StockDiscrepancyItem
  stock_movement_id?: number
  pending_delta?: number
}
export interface CorrectionItem {
  id: number
  sale_id: string | null
  catalog_id: number
  catalog_name?: string | null
  qty: number
  refund_method: string
  refund_amount: number
  stock_movement_id: number | null
  direction?: string | null
  sale_status?: string | null
}
export interface Correction {
  id: number
  reference_type: string
  reference_id: string
  reason: string
  actor: string
  time: string
  operation_id: string | null
  act_koreksi: string
  refund_method: string
  refund_amount: number
  payload_fingerprint: string | null
  items: CorrectionItem[]
}
export interface CorrectionListResponse {
  ok: true
  corrections: Correction[]
  total?: number
  limit?: number
  offset?: number
}
export interface CorrectionRequest {
  action: 'add'
  operation_id: string
  reference_type: 'sale' | 'stock_movement'
  reference_id: string
  reason: string
  act_koreksi: 'batal' | 'retur' | 'penyesuaian'
  refund_method?: string
  items?: Array<{ catalog_id: number; qty: number; refund_method?: string; refund_amount?: number }>
  direction?: string
  qty_kembali?: number
  refund_confirmed?: boolean
}
export interface CorrectionResponse {
  ok: true
  duplicate: boolean
  correction: Correction
}
export interface CashierItem {
  user: string
  role: string
  is_active: number
  active_shift: number
}
export interface CashierListResponse {
  ok: true
  cashiers: CashierItem[]
}
export interface CashierMutationResponse {
  ok: true
  user: string
  role?: string
  is_active?: number
}

export function openShift(request: OpenShiftRequest): Promise<OpenShiftResponse | null> {
  return apiPost<OpenShiftResponse>('/open', request)
}

export function receiveDelivery(request: DeliveryRequest): Promise<DeliveryResponse | null> {
  return apiPost<DeliveryResponse>('/delivery', request)
}

export function allocateDeliveryReference(request: DeliveryReferenceRequest): Promise<DeliveryReferenceResponse | null> {
  return apiPost<DeliveryReferenceResponse>('/delivery-reference', request)
}

export function previewClose(shift: number, expenses?: number): Promise<PreviewCloseResponse | null> {
  return apiPost<PreviewCloseResponse>('/preview-close', expenses === undefined ? { shift } : { shift, expenses })
}

export function closeShift(request: CloseRequest): Promise<CloseResponse | null> {
  return apiPost<CloseResponse>('/close', request)
}

export function listCatalog(): Promise<CatalogResponse | null> {
  return apiPost<CatalogResponse>('/catalog', { action: 'list' })
}

export function listKrmItems(): Promise<KrmItemsResponse | null> {
  return apiPost<KrmItemsResponse>('/catalog', { action: 'delivery-items' })
}

export async function submitSale(payload: SaleRequest): Promise<SaleResponse> {
  return apiPost<SaleResponse>('/sale', payload)
}

export async function getSaleStatus(payload: { key: string; fingerprint: string }): Promise<SaleStatusResponse> {
  return apiPost<SaleStatusResponse>('/sale', { action: 'status', key: payload.key, fingerprint: payload.fingerprint })
}

export interface ProductCategoryItem { id: number; name: string; is_active: number }
export interface ProductCategoryResponse { ok: true; categories: ProductCategoryItem[] }

export function listCategories(): Promise<ProductCategoryResponse | null> {
  return apiPost<ProductCategoryResponse>('/product-category', { action: 'list' })
}

export function addProductCategory(name: string): Promise<{ ok: true; id: number } | null> {
  return apiPost<{ ok: true; id: number }>('/product-category', { action: 'add', name })
}

export function updateProductCategory(payload: { id: number; name?: string; is_active?: number }): Promise<{ ok: true } | null> {
  return apiPost<{ ok: true }>('/product-category', { action: 'update', ...payload })
}

export function addCatalog(payload: {
  name: string; price: number; type?: string; unit?: string; branch_id?: string
  stock_mode?: string | null; category_id?: number | null
}): Promise<{ ok: true; id: number } | null> {
  return apiPost<{ ok: true; id: number }>('/catalog', { action: 'add', ...payload })
}

export function updateCatalog(payload: {
  id: number; name: string; price: number; is_active: number
  stock_mode?: string | null; category_id?: number | null
  type?: string; unit?: string
}): Promise<{ ok: true } | null> {
  return apiPost<{ ok: true }>('/catalog', { action: 'update', ...payload })
}

export function listPackageComposition(): Promise<PackageCompositionResponse | null> {
  return apiPost<PackageCompositionResponse>('/package-composition', { action: 'list' })
}

export function addPackageComposition(payload: {
  package_id: number; component_id: number; quantity: number
}): Promise<{ ok: true } | null> {
  return apiPost<{ ok: true }>('/package-composition', { action: 'add', ...payload })
}

export function listStockMovements(limit = 50, offset = 0): Promise<StockMovementResponse | null> {
  return apiPost<StockMovementResponse>('/stock-movement', { limit, offset })
}

export function listStockDiscrepancies(check_status?: string): Promise<StockDiscrepancyResponse | null> {
  return apiPost<StockDiscrepancyResponse>(
    '/stock-discrepancy',
    check_status ? { action: 'list', check_status } : { action: 'list' },
  )
}
export function getStockDiscrepancy(caseId: number): Promise<DiscrepancyDetailResponse | null> {
  return apiPost<DiscrepancyDetailResponse>('/stock-discrepancy', { action: 'get', case_id: caseId })
}
export function approveStockDiscrepancy(
  caseId: number,
  caseVersion: number,
  anchorPhysical: number,
  anchorBookStock: number,
  reason: string,
): Promise<DiscrepancyActionResponse | null> {
  return apiPost<DiscrepancyActionResponse>('/stock-discrepancy', {
    action: 'approve',
    case_id: caseId,
    case_version: caseVersion,
    anchor_physical: anchorPhysical,
    anchor_book_stock: anchorBookStock,
    reason,
  })
}
export function rejectStockDiscrepancy(
  caseId: number,
  caseVersion: number,
  reason: string,
): Promise<DiscrepancyActionResponse | null> {
  return apiPost<DiscrepancyActionResponse>('/stock-discrepancy', {
    action: 'reject',
    case_id: caseId,
    case_version: caseVersion,
    reason,
  })
}
export function recountStockDiscrepancy(
  caseId: number,
  physicalQuantity: number,
  note?: string,
): Promise<DiscrepancyActionResponse | null> {
  return apiPost<DiscrepancyActionResponse>('/stock-discrepancy', {
    action: 'recount',
    case_id: caseId,
    physical_quantity: physicalQuantity,
    note,
  })
}
export function listCorrections(request: { limit?: number; offset?: number; q?: string; act?: string } = {}): Promise<CorrectionListResponse | null> {
  return apiPost<CorrectionListResponse>('/correction', { action: 'list', ...request })
}
export function createCorrection(request: CorrectionRequest): Promise<CorrectionResponse | null> {
  return apiPost<CorrectionResponse>('/correction', request)
}
export function listCashiers(): Promise<CashierListResponse | null> {
  return apiPost<CashierListResponse>('/cashier', { action: 'list' })
}
export function addCashier(user: string, password: string, role: 'owner' | 'kasir'): Promise<CashierMutationResponse | null> {
  return apiPost<CashierMutationResponse>('/cashier', { action: 'add', user, password, role })
}
export function updateCashier(user: string, is_active: boolean): Promise<CashierMutationResponse | null> {
  return apiPost<CashierMutationResponse>('/cashier', { action: 'update', user, is_active })
}

// F-01: riwayat kiriman read-only. Owner melihat semua KRM cabang PLAJU;
// kasir hanya melihat miliknya (server men-scoping berdasarkan session).
export interface DeliveryHistoryItem {
  shift_id: number
  ref: string
  receiver: string
  received_at: string
  source: string | null
  note: string | null
  operation_id: string | null
  item_count: number
  total_quantity: number
}
export interface DeliveryHistoryResponse {
  ok: true
  items: DeliveryHistoryItem[]
  total: number
  limit: number
  offset: number
}
export function listDeliveryHistory(limit = 50, offset = 0): Promise<DeliveryHistoryResponse | null> {
  return apiPost<DeliveryHistoryResponse>('/delivery', { action: 'list', limit, offset })
}
export interface DeliveryHistoryDetail {
  header: DeliveryHistoryItem & { payload_fingerprint?: string | null }
  items: Array<{
    catalog_id: number
    quantity: number
    historical_name?: string | null
    unit_snapshot?: string | null
    stock_movement_id?: number | null
  }>
  legacy: boolean
}
export function getDeliveryDetail(shift: number, ref: string): Promise<DeliveryHistoryDetail | null> {
  return apiPost<DeliveryHistoryDetail>('/delivery', { action: 'detail', shift, ref })
}

// F-02: saldo & ketersediaan read-only (FR-EXT-INV-003). Tanpa endpoint mutasi.
export interface InventoryRow {
  catalog_id: number
  name: string
  unit: string
  stock_mode: 'independent' | 'shared_pool' | 'untracked'
  is_internal: boolean
  system_quantity: number | null
  book_stock: number | null
  pending_delta: number | null
  projected_physical: number | null
  safe_available: number | null
  available_quantity: number | null
  can_receive: boolean
  can_sell: boolean
  case_status: string | null
  case_version: number | null
}
export interface InitialInventoryProduct {
  catalog_id: number
  name: string
  unit: string
  is_internal: boolean
}
export interface InitialInventoryItem {
  stock_movement_id: number
  catalog_id: number
  name: string
  unit: string
  quantity: number
  actor: string
  time: string
  reason: string
}
export interface InitialInventoryStatus {
  origin_initialized: boolean
  recorded: boolean
  eligible: boolean
  recorded_at: string | null
  recorded_by: string | null
  reason: string | null
  operation_id: string | null
  item_count: number
  total_quantity: number
  items: InitialInventoryItem[]
  products: InitialInventoryProduct[]
  unavailable_reason: string | null
}
export interface InventoryResponse {
  ok: true
  inventory: InventoryRow[]
  initial_balance?: InitialInventoryStatus
}
export interface InitialInventoryRequest {
  operation_id: string
  reason?: string
  items: Array<{ catalog_id: number; quantity: number }>
}
export interface InitialInventoryResponse {
  ok: true
  duplicate?: boolean
  initial_balance: InitialInventoryStatus
}
export function listInventory(): Promise<InventoryResponse | null> {
  return apiPost<InventoryResponse>('/inventory', { action: 'list' })
}
export function getInitialInventoryStatus(): Promise<InitialInventoryResponse | null> {
  return apiPost<InitialInventoryResponse>('/initial-inventory', { action: 'status' })
}
export function recordInitialInventory(
  payload: InitialInventoryRequest,
): Promise<InitialInventoryResponse | null> {
  return apiPost<InitialInventoryResponse>('/initial-inventory', { action: 'record', ...payload })
}

// R03: status read-only. Legacy {shift, ref, qty} dipertahankan selama
// kompatibilitas; status baru {shift, ref, operation_id} empat outcome.
export interface LegacyDeliveryStatusRequest { shift: number; ref: string; qty: number }
export type LegacyDeliveryStatusState = 'recorded' | 'not_recorded' | 'conflict'
export interface LegacyDeliveryStatusResponse {
  ok: true
  shift: number
  ref: string
  qty: number
  state: LegacyDeliveryStatusState
}
export type DeliveryStatusState = 'recorded' | 'not_recorded' | 'unverifiable' | 'conflict'
export interface NewDeliveryStatusRequest { shift: number; ref: string; operation_id: string }
export interface NewDeliveryStatusResponse {
  ok: true
  action: 'status'
  state: DeliveryStatusState
  ref: string
  fingerprint: string | null
  items: DeliveryItemInput[]
}
/** Alias nama lama (legacy) dipertahankan untuk kompatibilitas impor existing. */
export type DeliveryStatusRequest = LegacyDeliveryStatusRequest
export type DeliveryStatusResponse = LegacyDeliveryStatusResponse

export function getLegacyDeliveryStatus(request: LegacyDeliveryStatusRequest): Promise<LegacyDeliveryStatusResponse | null> {
  return apiPost<LegacyDeliveryStatusResponse>('/delivery', { action: 'status', ...request })
}

export function getDeliveryStatus(request: NewDeliveryStatusRequest): Promise<NewDeliveryStatusResponse | null> {
  return apiPost<NewDeliveryStatusResponse>('/delivery', { action: 'status', ...request })
}

// F3-EXT: fingerprint kanonis KRM — mirror persis algoritma backend
// (API_CONTRACT §13.2): JSON terkunci terurut leksikografis, items terurut
// catalog_id, string NFC, nilai kosong -> null, v=f3ext-krm-v1, SHA-256 hex.
export interface DeliveryFingerprintArgs {
  branch_id: string
  duty_id: number
  receiver: string
  ref: string
  source?: string | null
  note?: string | null
  items: DeliveryItemInput[]
}

function canonicalText(value: string | null | undefined): string | null {
  return value ? value.normalize('NFC') : null
}

export function canonicalDeliveryPayload(args: DeliveryFingerprintArgs): string {
  const items = [...args.items]
    .sort((a, b) => a.catalog_id - b.catalog_id)
    .map((i) => ({ catalog_id: i.catalog_id, quantity: i.quantity }))
  return JSON.stringify({
    branch_id: args.branch_id,
    duty_id: args.duty_id,
    items,
    note: canonicalText(args.note),
    receiver: args.receiver,
    ref: args.ref,
    source: canonicalText(args.source),
    v: 'f3ext-krm-v1',
  })
}

export async function deliveryFingerprint(args: DeliveryFingerprintArgs): Promise<string> {
  const data = new TextEncoder().encode(canonicalDeliveryPayload(args))
  const digest = await crypto.subtle.digest('SHA-256', data)
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}


