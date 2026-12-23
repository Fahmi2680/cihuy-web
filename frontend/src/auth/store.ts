/**
 * Authentication state management.
 *
 * Session data lives only in HttpOnly cookies — never in
 * localStorage, sessionStorage, IndexedDB, or React state.
 * This store tracks the UI-facing authentication state derived
 * from server responses (/api/session).
 *
 * Browser JavaScript cannot read the HttpOnly session cookie.
 *
 * Auth states:
 * - initializing: auth has not yet been validated (app startup)
 * - unauthenticated: no valid session
 * - authenticated: valid session, user and role known
 * - unavailable: network/backend failure, session validity unknown
 */

import type { AuthSession, LoginResponse } from '@/types/index'
import { login as apiLogin, logout as apiLogout, clearAuthState, refreshSessionCsrfToken, apiGetSession, isApiError } from '@/api/client'

const AUTO_REFRESH_INTERVAL_MS = 60000 // Check session every 60s

export type AuthStatus = 'initializing' | 'unauthenticated' | 'authenticated' | 'unavailable';

let session: AuthSession = {
  user: '',
  role: null,
  authenticated: false,
  loading: true,
}

let authStatus: AuthStatus = 'initializing'
let listeners: Array<(s: AuthSession, status: AuthStatus) => void> = []
let refreshTimer: ReturnType<typeof setTimeout> | null = null
let initPromise: Promise<void> | null = null
let sessionGeneration = 0
let validating: Promise<AuthSession> | null = null

/** Read current session token for CSRF-bound requests (kept in sync with client.ts). */
let csrfToken: string | null = null

function notify() {
  listeners.forEach((fn) => fn(session, authStatus))
}

function startSessionRefresh() {
  if (refreshTimer) clearTimeout(refreshTimer)
  refreshTimer = setTimeout(async () => {
    await validateSession()
    if (refreshTimer) startSessionRefresh()
  }, AUTO_REFRESH_INTERVAL_MS)
}

function stopSessionRefresh() {
  if (refreshTimer) {
    clearTimeout(refreshTimer)
    refreshTimer = null
  }
}

/**
 * Validate session against the server.
 * Only confirmed invalid/expired/revoked responses invalidate authentication.
 * Network or backend failures set status to 'unavailable' without clearing auth.
 */
export async function validateSession(): Promise<AuthSession> {
  if (validating) {
    // Coalesce concurrent refreshes so an older in-flight call cannot overwrite
    // newer authentication state set by login or a newer refresh.
    return validating
  }
  const generation = sessionGeneration
  validating = (async () => {
    try {
      const data = await apiGetSession(csrfToken)
      if (generation !== sessionGeneration) return session
      if (data && data.ok) {
        csrfToken = data.csrf_token ?? csrfToken ?? null
        session = {
          user: data.user,
          ...(data.displayName ? { displayName: data.displayName } : {}),
          role: data.role,
          authenticated: true,
          loading: false,
        }
        authStatus = 'authenticated'
      } else {
        session = {
          user: '',
          role: null,
          authenticated: false,
          loading: false,
        }
        authStatus = 'unauthenticated'
        csrfToken = null
        clearAuthState()
      }
    } catch (err: any) {
      if (generation !== sessionGeneration) return session
      // Only confirmed invalid/expired/revoked responses invalidate authentication.
      if (isApiError(err) && (err.type === 'UNAUTHENTICATED' || err.type === 'EXPIRED_OR_REVOKED')) {
        session = {
          user: '',
          role: null,
          authenticated: false,
          loading: false,
        }
        authStatus = 'unauthenticated'
        csrfToken = null
        clearAuthState()
      } else {
        // Network or backend failure — do NOT clear auth state.
        // Session validity is uncertain; mark as unavailable.
        authStatus = 'unavailable'
        session.loading = false
      }
    } finally {
      if (generation === sessionGeneration) validating = null
    }
    notify()
    return session
  })()
  return validating
}

/** 
 * Subscribe to auth state changes.
 * Returns an unsubscribe function.
 */
export function subscribe(listener: (s: AuthSession, status: AuthStatus) => void): () => void {
  listeners.push(listener)
  listener(session, authStatus)
  return () => {
    listeners = listeners.filter((l) => l !== listener)
  }
}

/**
 * Get the current auth state (synchronous, may be loading).
 */
export function getAuthState(): AuthSession {
  return session
}

/**
 * Get the current auth status.
 */
export function getAuthStatus(): AuthStatus {
  return authStatus
}

/**
 * Login: authenticate with username + password.
 * On success, redirects are handled by the caller (router).
 * Failed login restores the form to a usable state.
 */
export async function authenticate(
  username: string,
  password: string
): Promise<LoginResponse> {
  session = { ...session, loading: true }
  // Notify listeners of loading state without switching authStatus to
  // 'initializing' — that would make AppRoutes render null and unmount
  // LoginPage, causing setError in the catch below to be lost on a
  // different component instance.
  notify()

  try {
    const data = await apiLogin(username, password)

    session = {
      user: data.user,
      ...(data.displayName ? { displayName: data.displayName } : {}),
      role: data.role,
      authenticated: true,
      loading: false,
    }
    authStatus = 'authenticated'
    await refreshSessionCsrfToken()
    startSessionRefresh()
    notify()
    return data
  } catch (err: any) {
    // Failed login restores form to usable state
    session = {
      user: '',
      role: null,
      authenticated: false,
      loading: false,
    }
    // Don't clear to 'unauthenticated' on network errors — session may still be valid
    if (err.type === 'BACKEND_UNAVAILABLE' || err.type === 'NETWORK') {
      authStatus = 'unavailable'
    } else {
      authStatus = 'unauthenticated'
      clearAuthState()
    }
    notify()
    throw err
  }
}

/**
 * Logout: revoke session server-side, clear client state.
 * Only clears local state on server-confirmed success or definitive failure.
 * Network failures preserve local state and mark availability uncertain.
 */
export async function signOut(): Promise<void> {
  stopSessionRefresh()
  try {
    await apiLogout()
  } catch (err: any) {
    // Network or backend failure — preserve local state, mark unavailable.
    // Identity is preserved; do not falsely claim successful logout.
    if (err.type === 'BACKEND_UNAVAILABLE' || err.type === 'NETWORK') {
      authStatus = 'unavailable'
      session.loading = false
      notify()
      throw err
    }
  }
  clearRevokedSession()
}

/** Logout and self password changes already revoke the session on the server. */
export function clearRevokedSession(): void {
  stopSessionRefresh()
  sessionGeneration += 1
  validating = null
  csrfToken = null
  session = {
    user: '',
    role: null,
    authenticated: false,
    loading: false,
  }
  authStatus = 'unauthenticated'
  clearAuthState()
  notify()
}

/**
 * Initialize auth on app load: validate session.
 * Ensures initialization runs only once via a shared promise.
 */
export async function initAuth(): Promise<AuthSession> {
  if (initPromise) {
    await initPromise
    return session
  }

  initPromise = (async () => {
    stopSessionRefresh()
    await validateSession()
    if (session.authenticated) {
      startSessionRefresh()
    }
  })()

  try {
    await initPromise
  } finally {
    initPromise = null
  }
  return session
}

/**
 * Check if the current user is an owner.
 */
export function isOwner(): boolean {
  return session.authenticated && session.role === 'owner'
}

/**
 * Check if the current user is a kasir.
 */
export function isKasir(): boolean {
  return session.authenticated && session.role === 'kasir'
}
