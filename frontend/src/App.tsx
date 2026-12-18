/** AppRouter — F2 routing with role-based guards.
 *
 * Mounts one BrowserRouter for the entire authentication lifecycle so the
 * router is never toggled on/off by auth state. Auth is initialized once
 * at startup. Authenticated routes render inside the shared AppShell
 * (role-aware navigation + shared logout via store.signOut()).
 *
 * Frontend guards are UX controls only — backend authorization is authoritative.
 */

import { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Routes, Route, useNavigate } from 'react-router-dom'
import { initAuth, getAuthState, getAuthStatus, signOut, subscribe, validateSession } from '@/auth/store'
import { LoginPage } from '@/features/auth/LoginPage'
import { CashierDashboard } from '@/features/cashier/CashierDashboard'
import { OwnerDashboard } from '@/features/owner/OwnerDashboard'
import { OpenShiftPage } from '@/features/shifts/OpenShiftPage'
import { DeliveryPage } from '@/features/cashier/DeliveryPage'
import { DeliveryHistoryPage } from '@/features/history/DeliveryHistoryPage'
import { TransactionHistoryPage } from '@/features/f6/TransactionHistoryPage'
import { TransactionDetailPage } from '@/features/f6/TransactionDetailPage'
import { ShiftHistoryPage } from '@/features/f6/ShiftHistoryPage'
import { OwnerReportsPage } from '@/features/f6/OwnerReportsPage'
import { QrisReconciliationPage } from '@/features/f6/QrisReconciliationPage'
import { BackupRecoveryPage } from '@/features/f6/BackupRecoveryPage'
import { CloseShiftPage } from '@/features/cashier/CloseShiftPage'
import { CatalogPage } from '@/features/owner/CatalogPage'
import { InventoryPage } from '@/features/owner/InventoryPage'
import { OwnerAccountsPage } from '@/features/owner/OwnerAccountsPage'
import { OwnerCorrectionsPage } from '@/features/owner/OwnerCorrectionsPage'
import { PosPage } from '@/features/cashier/PosPage'
import { AppShell } from '@/components/layout'
import Button from '@/components/ui/Button'
import type { AuthSession } from '@/types/index'

function UnavailableState() {
  const [retrying, setRetrying] = useState(false)
  const handleRetry = async () => {
    setRetrying(true)
    try {
      await validateSession()
    } finally {
      setRetrying(false)
    }
  }
  return (
    <div className="min-h-[1024px] flex flex-col items-center justify-center px-gutter-md py-gutter-lg bg-surface text-on-surface">
      <div className="max-w-[420px] mx-auto bg-surface-lowest border border-border-outline-variant rounded-lg p-gutter-lg shadow-sm text-center">
        <span className="material-symbols-outlined text-[48px] text-error block mx-auto mb-gutter-md" aria-hidden="true">cloud_off</span>
        <h2 className="font-title text-title-lg text-on-surface mb-gutter-sm">Server tidak dapat dijangkau</h2>
        <p className="font-body text-body-md text-on-surface-variant mb-gutter-lg">Koneksi ke server Cabang Plaju terputus. Periksa jaringan Wi-Fi toko lalu coba kembali.</p>
        <Button type="button" variant="primary" loading={retrying} disabled={retrying} onClick={handleRetry} className="w-full">
          Coba lagi
        </Button>
      </div>
    </div>
  )
}

function RoleRedirect() {
  const authState = getAuthState()
  if (!authState.authenticated) {
    return <Navigate to="/login" replace />
  }
  if (authState.role === 'owner') {
    return <Navigate to="/owner/dashboard" replace />
  }
  return <Navigate to="/dashboard" replace />
}

function AppRoutes() {
  const [authState, setAuthState] = useState<AuthSession>(getAuthState())
  const [authStatus, setAuthStatus] = useState<string>(getAuthStatus())
  const navigate = useNavigate()

  useEffect(() => {
    initAuth().then((s) => {
      setAuthState(s)
      setAuthStatus(getAuthStatus())
    })
  }, [])

  useEffect(() => {
    const unsub = subscribe((s, status) => {
      setAuthState(s)
      setAuthStatus(status)
      // After login/restore, go to the role dashboard — but preserve deep links
      // (e.g. /inventory/*, /owner/catalog) instead of bouncing them to /dashboard.
      if (s.authenticated && !s.loading) {
        const path = window.location.pathname
        if (path === '/' || path === '/login') {
          navigate(s.role === 'owner' ? '/owner/dashboard' : '/dashboard', { replace: true })
        }
      }
    })
    return unsub
  }, [navigate])

  const handleAuthenticated = useCallback(
    (role: 'owner' | 'kasir') => {
      navigate(role === 'owner' ? '/owner/dashboard' : '/dashboard', { replace: true })
    },
    [navigate],
  )

  const handleLogout = () => {
    signOut()
  }

  // Explicit initializing state: never a blank screen, never an assumed role.
  if (authStatus === 'initializing') {
    return null
  }

  // Session validity uncertain (network/backend failure). Do not show
  // protected content or assume logout succeeded — offer retry instead.
  if (authStatus === 'unavailable') {
    return <UnavailableState />
  }

  if (!authState.authenticated) {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage onAuthenticated={handleAuthenticated} showNetworkError={authStatus === 'unavailable'} />} />
        <Route path="/" element={<Navigate to="/login" replace />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }

  return (
    <Routes>
      <Route path="/login" element={<LoginPage onAuthenticated={handleAuthenticated} />} />
      <Route element={<AppShell role={authState.role} userName={authState.displayName ?? authState.user} branch="Cabang Plaju" onLogout={handleLogout} />}>
        <Route path="/dashboard" element={<CashierDashboard operatorName={authState.user} greetingName={authState.displayName ?? authState.user} role={authState.role} />} />
        <Route path="/owner/dashboard" element={authState.role === 'owner' ? <OwnerDashboard operatorName={authState.user} greetingName={authState.displayName ?? authState.user} role={authState.role} /> : <Navigate to="/dashboard" replace />} />
        <Route path="/inventory/open" element={<OpenShiftPage />} />
        <Route path="/inventory/delivery" element={<DeliveryPage />} />
        <Route path="/inventory/history" element={<DeliveryHistoryPage />} />
        <Route path="/inventory/close" element={<CloseShiftPage />} />
        <Route path="/owner/catalog" element={authState.role === 'owner' ? <CatalogPage /> : <Navigate to="/dashboard" replace />} />
        <Route path="/owner/inventory" element={authState.role === 'owner' ? <InventoryPage /> : <Navigate to="/dashboard" replace />} />
        <Route path="/owner/accounts" element={authState.role === 'owner' ? <OwnerAccountsPage /> : <Navigate to="/dashboard" replace />} />
        <Route path="/owner/corrections" element={authState.role === 'owner' ? <OwnerCorrectionsPage /> : <Navigate to="/dashboard" replace />} />
        <Route path="/history" element={<TransactionHistoryPage />} />
        <Route path="/transactions/:saleKey" element={<TransactionDetailPage />} />
        <Route path="/shift-history" element={<ShiftHistoryPage />} />
        <Route path="/owner/reports" element={authState.role === 'owner' ? <OwnerReportsPage /> : <Navigate to="/dashboard" replace />} />
        <Route path="/owner/qris-reconciliation" element={authState.role === 'owner' ? <QrisReconciliationPage /> : <Navigate to="/dashboard" replace />} />
        <Route path="/owner/backup" element={authState.role === 'owner' ? <BackupRecoveryPage /> : <Navigate to="/dashboard" replace />} />
        <Route path="/pos" element={<PosPage />} />
      </Route>
      <Route path="/" element={<RoleRedirect />} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  )
}

export function AppRouter() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}

export default AppRouter
