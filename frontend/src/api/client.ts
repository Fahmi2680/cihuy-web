/** Same-origin cookie authentication. No token storage and no automatic POST retries. */
import type { ClassifiedApiError, LoginResponse, LogoutResponse, SessionResponse } from '@/types/index'
import { ApiErrorType } from '@/types/index'

const API_BASE = '/api'
const REQUEST_TIMEOUT_MS = 10_000

/** CSRF token bound to the current authenticated session. Null before login / after logout. */
let sessionCsrfToken: string | null = null

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function isApiError(value: unknown): value is ClassifiedApiError {
  return record(value) && Object.values(ApiErrorType).some(type => type === value.type)
    && typeof value.status === 'number' && typeof value.message === 'string' && typeof value.retryable === 'boolean'
}

export function classifyApiError(status: number, body: unknown): ClassifiedApiError {
  const detail = record(body) && typeof body.error === 'string' ? body.error : ''
  if (!status || status >= 500 && status !== 501) return { type: 'BACKEND_UNAVAILABLE', message: 'Server tidak dapat dijangkau', retryable: true, status }
  if (status === 401) return { type: 'UNAUTHENTICATED', message: 'Sesi tidak berlaku', retryable: false, status }
  if (status === 403) return { type: /origin/i.test(detail) ? 'INVALID_ORIGIN' : 'FORBIDDEN', message: 'Akses ditolak', retryable: false, status }
  if (status === 429) return { type: 'RATE_LIMITED', message: 'Terlalu banyak percobaan masuk. Coba lagi nanti.', retryable: true, status }
  return { type: 'UNKNOWN', message: detail || `HTTP ${status}`, retryable: false, status }
}

function malformed(status: number) {
  return classifyApiError(status, { error: 'Respons server tidak valid' })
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
        throw { ...error, type: 'INVALID_CREDENTIALS', message: 'Username atau kata sandi tidak sesuai.' }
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
// Authenticated POSTs reuse the session-bound token and refresh once on 403.
async function post(path: string, payload: unknown, options: { freshCsrf?: boolean } = {}) {
  let token = options.freshCsrf ? null : sessionCsrfToken
  if (!token) {
    const { body, status } = await request('/csrf-token')
    if (typeof body.csrf_token !== 'string' || !body.csrf_token.trim()) throw malformed(status)
    token = body.csrf_token
    if (!options.freshCsrf) sessionCsrfToken = token
  }
  const attempt = async (t: string) => request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': t },
    body: JSON.stringify(payload),
  })
  // SEC-02: request() throws on non-OK, so a status check after await is
  // unreachable. Refresh/retry exactly once ONLY for a server-confirmed
  // pre-mutation CSRF rejection (403 FORBIDDEN, http types) — never for
  // network failures, backend outages, origin rejections, or ambiguous
  // mutation outcomes.
  try {
    return await attempt(token)
  } catch (error) {
    const confirmedCsrf = isApiError(error)
      && error.status === 403
      && error.type === 'FORBIDDEN'
      && !options.freshCsrf
      && Boolean(sessionCsrfToken)
      && token === sessionCsrfToken
    if (!confirmedCsrf) throw error
    await refreshSessionCsrfToken()
    const next = sessionCsrfToken
    if (!next || next === token) throw error
    return attempt(next)
  }
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const { body, status } = await post('/login', { user: username, password }, { freshCsrf: true })
  return identity(body, status)
}

export async function getSession(csrfToken?: string): Promise<SessionResponse | null> {
  const headers: Record<string, string> = { Accept: 'application/json', ...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {}) }
  const { body, status } = await request('/session', { headers })
  return { ...identity(body, status), authenticated: true, csrf_token: typeof body.csrf_token === 'string' ? body.csrf_token : undefined }
}export async function logout(): Promise<LogoutResponse> {
  await post('/logout', {})
  return { ok: true }
}

/** Clear the remembered CSRF token (logout / session change). No secrets are stored. */
export function clearAuthState(): void {
  sessionCsrfToken = null
}

/** Refresh the session-bound CSRF token without side effects; keeps previous token on failure. */
export async function refreshSessionCsrfToken(): Promise<void> {
  try {
    const { body } = await request('/csrf-token')
    if (typeof body.csrf_token === 'string' && body.csrf_token.trim()) sessionCsrfToken = body.csrf_token
  } catch {
    // Keep the previous token; callers decide what to do on failure.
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

export interface DeliveryRequest { shift: number; qty: number; ref: string }
export interface DeliveryResponse { ok: true; stock: number; duplicate?: boolean }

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
  preview_expected?: number
  preview_stock?: number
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


