/** Same-origin cookie authentication. One guarded CSRF refresh/retry only. */
import type { ClassifiedApiError, LoginResponse, LogoutResponse, SessionResponse } from '@/types/index'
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
      if (path === '/login' && response.status === 401) {
        const stale = body && record(body) && body.code === 'bootstrap_stale'
        throw stale
          ? { ...error, type: 'UNAUTHENTICATED', message: 'Sesi lama tidak berlaku; silakan masuk lagi.' }
          : { ...error, type: 'INVALID_CREDENTIALS', message: 'Username atau kata sandi tidak sesuai.' }
      }
      throw error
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
export interface StateResponse {
  ok: true
  supports_delivery: boolean
  branch: string
  stock: number
  role: 'owner' | 'kasir'
  active: { id: number; slot: string; user: string } | null
  busy: boolean
  shift_state?: 'none' | 'own' | 'other'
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
// F3: Shift, delivery, closing, catalog, inventory (server-authoritative).
// ---------------------------------------------------------------------------

export interface OpenShiftRequest {
  slot: 'Pagi' | 'Sore'
  incoming: number
  physical: number
  float_cash: number
}
export interface OpenShiftResponse { ok: true; stock: number }

export interface DeliveryRequest { shift: number; qty: number; ref: string; operation_id?: string }
export interface DeliveryResponse { ok: true; stock: number; duplicate?: boolean }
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

export interface PreviewCloseResponse {
  ok: true
  shift?: number
  expected: number
  cash_sales: number
  qr_sales: number
  float_cash: number
  expenses: number
  stock: number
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
}
export interface CloseResponse { ok: true; expected: number; cash_diff: number; phys_diff: number }

export interface CatalogItem {
  id: number
  name: string
  price: number
  type: string
  unit: string
  branch_id: string
  is_active: number
  photo_ref?: string | null
}
export interface CatalogResponse { ok: true; catalog: CatalogItem[] }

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
  sys_stock_at_audit: number
  phys_stock_at_audit: number
  diff: number
  reason?: string
  reporter: string
  reported_at: string
  check_status: string
  idempotency_key?: string
}
export interface StockDiscrepancyResponse { ok: true; discrepancies: StockDiscrepancyItem[]; pending_count?: number; total_count?: number; limit?: number }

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

export function addCatalog(payload: {
  name: string; price: number; type?: string; unit?: string; branch_id?: string
}): Promise<{ ok: true; id: number } | null> {
  return apiPost<{ ok: true; id: number }>('/catalog', { action: 'add', ...payload })
}

export function updateCatalog(payload: {
  id: number; name: string; price: number; is_active: number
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

// R03: status read-only untuk tuple kiriman asli. Tidak mengubah stok/mutasi.
export interface DeliveryStatusRequest { shift: number; ref: string; qty: number }
export type DeliveryStatusState = 'recorded' | 'not_recorded' | 'conflict'
export interface DeliveryStatusResponse {
  ok: true
  shift: number
  ref: string
  qty: number
  state: DeliveryStatusState
}

export function getDeliveryStatus(request: DeliveryStatusRequest): Promise<DeliveryStatusResponse | null> {
  return apiPost<DeliveryStatusResponse>('/delivery', { action: 'status', ...request })
}


