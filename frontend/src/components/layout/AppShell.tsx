/**
 * AppShell — Stitch design system.
 * Shared application layout: sidebar + main content area.
 * Role-aware: renders OwnerSidebar or CashierSidebar based on auth role.
 */

import { useState } from 'react'
import { Outlet, NavLink } from 'react-router-dom'
import { PasswordModal } from '@/features/auth/PasswordModal'
import logo from '@/assets/logo.jpg'
import { ResponsiveDrawer } from '@/components/ui/ResponsiveDrawer'
import { ConfirmationDialog } from '@/components/ui/ConfirmationDialog'
import { ShiftStatusProvider } from '@/features/f3/ShiftStatusProvider'

interface AppShellProps {
  role: 'owner' | 'kasir'
  userName: string
  branch: string
  onLogout: () => void
}

interface NavItem {
  href: string
  label: string
  icon: string
  unavailable?: boolean
}

const NAV_ITEMS: Record<'kasir' | 'owner', NavItem[]> = {
  kasir: [
    { href: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
    { href: '/inventory/open', label: 'Buka Shift', icon: 'login' },
    { href: '/inventory/delivery', label: 'Terima Kiriman Stok', icon: 'inventory_2' },
    { href: '/inventory/history', label: 'Riwayat Kiriman', icon: 'history' },
    { href: '/inventory/close', label: 'Tutup Shift', icon: 'lock_clock' },
    { href: '/pos', label: 'Catat Penjualan', icon: 'point_of_sale' },
    { href: '/history', label: 'Riwayat Transaksi', icon: 'receipt_long' },
    { href: '/shift-history', label: 'Riwayat Shift', icon: 'schedule' },
  ],
  owner: [
    { href: '/owner/dashboard', label: 'Dashboard', icon: 'dashboard' },
    { href: '/inventory/open', label: 'Buka Shift', icon: 'login' },
    { href: '/owner/catalog', label: 'Produk', icon: 'restaurant_menu' },
    { href: '/owner/inventory', label: 'Inventori', icon: 'inventory_2' },
    { href: '/inventory/history', label: 'Riwayat Kiriman', icon: 'history' },
    { href: '/pos', label: 'Kasir / POS', icon: 'point_of_sale' },
    { href: '/owner/accounts', label: 'Akun Kasir', icon: 'badge' },
    { href: '/owner/corrections', label: 'Koreksi', icon: 'tune' },
    { href: '/history', label: 'Riwayat Transaksi', icon: 'receipt_long' },
    { href: '/shift-history', label: 'Riwayat Shift', icon: 'schedule' },
    { href: '/owner/qris-reconciliation', label: 'Rekonsiliasi QRIS', icon: 'qr_code_scanner' },
    { href: '/owner/reports', label: 'Laporan', icon: 'analytics' },
    { href: '/owner/backup', label: 'Backup/Recovery', icon: 'backup' },
  ],
};

export function AppShell({
  role,
  userName,
  branch = 'Cabang Plaju',
  onLogout,
}: AppShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [confirmLogout, setConfirmLogout] = useState(false)
  const items = NAV_ITEMS[role]
  const [changingPassword, setChangingPassword] = useState(false)
  const identity = (
    <button
      type="button"
      aria-label="Ganti Kata Sandi"
      title="Ganti Kata Sandi"
      aria-haspopup="dialog"
      onClick={() => { setDrawerOpen(false); setChangingPassword(true) }}
      className="flex min-h-[44px] items-center gap-gutter-sm px-gutter-xs text-left rounded hover:bg-surface-container-low"
    >
      <span className="material-symbols-outlined w-9 h-9 rounded-full bg-primary-container text-on-primary-container flex items-center justify-center shrink-0" aria-hidden="true">
        {role === 'owner' ? 'verified_user' : 'person'}
      </span>
      <span className="flex flex-col flex-1 min-w-0">
        <span className="font-label text-label-lg text-on-surface truncate">{userName}</span>
        <span className="font-body text-body-sm text-on-surface-variant truncate">
          {role === 'owner' ? 'Owner' : 'Kasir'} • {branch}
        </span>
      </span>
      <span className="material-symbols-outlined text-[20px] text-outline" aria-hidden="true">key</span>
    </button>
  )


  return (
    <div className="h-[100dvh] w-full max-w-full flex flex-col lg:flex-row overflow-x-hidden">
      {/* Sidebar */}
      <aside
        id="app-sidebar"
        className={`fixed inset-y-0 left-0 z-50 w-[260px] bg-surface-lowest border-r border-border-outline-variant flex flex-col h-full transform -translate-x-full lg:translate-x-0 lg:static transition-transform duration-surface-enter`}
      >
        <div className="flex flex-col gap-gutter-lg p-gutter-md shrink-0">
          <div className="flex items-center justify-between gap-gutter-sm px-gutter-xs py-gutter-xs">
            <div className="flex items-center gap-gutter-sm">
              <img
                src={logo}
                alt="Logo Dimsum Mentai Cihuy"
                className="w-10 h-10 object-contain rounded border border-border-outline-variant bg-surface-lowest p-0.5 shrink-0"
              />
              <div className="flex flex-col">
                <span className="font-title text-title-md text-on-surface leading-tight">Dimsum Cihuy</span>
                <span className="font-label text-label-md text-on-surface-variant">{branch}</span>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              aria-label="Tutup menu"
              className="lg:hidden p-gutter-xs text-on-surface-variant hover:text-on-surface rounded"
            >
              <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                close
              </span>
            </button>
          </div>
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Buka menu"
            className="lg:hidden p-gutter-xs text-on-surface-variant hover:text-on-surface rounded"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">menu</span>
            <span className="font-label text-label-lg">Buka menu</span>
          </button>
        </div>
        <nav
          aria-label="Navigasi"
          className="flex-1 min-h-0 overflow-y-auto flex flex-col gap-gutter-xs p-gutter-md"
        >
          {items.map((item) => item.unavailable ? (
            <span
              key={item.label}
              aria-disabled="true"
              title="Belum tersedia"
              className="flex items-center gap-gutter-sm px-gutter-md py-gutter-sm min-h-[40px] rounded font-label text-label-lg text-outline cursor-not-allowed"
            >
              <span className="material-symbols-outlined text-[20px]" aria-hidden="true">{item.icon}</span>
              <span data-design-text-token="label-lg">{item.label}</span>
              <span className="font-label text-label-md">(Segera)</span>
            </span>
          ) : (
            <NavLink
              key={item.href}
              to={item.href}
              className={({ isActive }) => `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm min-h-[40px] rounded font-label text-label-lg transition-colors duration-state-change ${
                isActive
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
              }`}
            >
              <span className="material-symbols-outlined text-[20px]" aria-hidden="true">{item.icon}</span>
              <span data-design-text-token="label-lg">{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="p-gutter-md border-t border-border-outline-variant flex flex-col gap-gutter-sm shrink-0">
          <div className="hidden lg:contents">{identity}</div>
          <button
            type="button"
            onClick={() => setConfirmLogout(true)}
            className="flex items-center gap-gutter-sm px-gutter-md py-gutter-sm min-h-[40px] rounded border border-border-outline-variant text-on-surface hover:bg-error-container hover:text-on-error-container transition-colors duration-state-change"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              logout
            </span>
            <span data-design-text-token="label-lg" className="font-label text-label-lg">
              Keluar
            </span>
          </button>
        </div>
      </aside>

      {/* Mobile drawer backdrop */}
      <ResponsiveDrawer
        isOpen={drawerOpen}
        onClose={() => setDrawerOpen(false)}
      >
        <div className="p-gutter-md">
          <button
            type="button"
            onClick={() => setDrawerOpen(false)}
            aria-label="Tutup menu"
            className="p-gutter-xs text-on-surface-variant hover:text-on-surface rounded"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              close
            </span>
          </button>
          <nav aria-label="Navigasi" className="flex flex-col gap-gutter-xs mt-gutter-md">
            {items.map((item) => item.unavailable ? (
              <span
                key={item.label}
                aria-disabled="true"
                title="Belum tersedia"
                className="flex items-center gap-gutter-sm px-gutter-md py-gutter-sm min-h-[44px] rounded font-label text-label-lg text-outline cursor-not-allowed"
              >
                <span className="material-symbols-outlined text-[20px]" aria-hidden="true">{item.icon}</span>
                <span data-design-text-token="label-lg">{item.label}</span>
                <span className="font-label text-label-md">(Segera)</span>
              </span>
            ) : (
              <NavLink
                key={item.href}
                to={item.href}
                onClick={() => setDrawerOpen(false)}
                className={({ isActive }) => `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm min-h-[44px] rounded font-label text-label-lg transition-colors duration-state-change ${
                  isActive
                    ? 'bg-primary-container text-on-primary-container'
                    : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
                }`}
              >
                <span className="material-symbols-outlined text-[20px]" aria-hidden="true">{item.icon}</span>
                <span data-design-text-token="label-lg">{item.label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="p-gutter-md border-t border-border-outline-variant flex flex-col gap-gutter-sm mt-gutter-md">
            {identity}
            <button
              type="button"
              onClick={() => { setConfirmLogout(true) }}
              className="flex items-center gap-gutter-sm px-gutter-md py-gutter-sm min-h-[44px] rounded border border-border-outline-variant text-on-surface hover:bg-error-container hover:text-on-error-container transition-colors duration-state-change"
            >
              <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                logout
              </span>
              <span data-design-text-token="label-lg" className="font-label text-label-lg">
                Keluar
              </span>
            </button>
          </div>
        </div>
      </ResponsiveDrawer>

      {changingPassword && <PasswordModal onClose={() => setChangingPassword(false)} />}

      <ConfirmationDialog
        data-testid="confirm-logout-dialog"
        isOpen={confirmLogout}
        onConfirm={() => { setConfirmLogout(false); onLogout() }}
        onCancel={() => setConfirmLogout(false)}
        title="Konfirmasi Keluar"
        message="Anda akan keluar dari sesi ini. Sesi di server akan dicabut."
        confirmLabel="Keluar"
        cancelLabel="Batal"
        confirmVariant="danger"
      />

      {/* Main content */}
      <div className="flex-1 basis-0 flex flex-col min-h-0 min-w-0 max-w-full overflow-x-hidden overflow-y-auto">
        <ShiftStatusProvider userName={userName}>
          <Outlet context={{ role, toggleDrawer: () => setDrawerOpen((o) => !o) }} />
        </ShiftStatusProvider>
      </div>
    </div>
  );
}
