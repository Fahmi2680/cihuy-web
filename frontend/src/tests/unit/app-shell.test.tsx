import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { AppShell } from '@/components/layout/AppShell'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'

describe('AppShell — F2-UI-07 viewport-aware desktop shell', () => {
  it('shell root follows the visible viewport (100dvh), not a fixed 1024px', () => {
    render(<MemoryRouter initialEntries={['/dashboard']}><AppShell role="kasir" userName="Kasir Pagi" branch="Cabang Plaju" onLogout={vi.fn()} /></MemoryRouter>)
    const aside = document.getElementById('app-sidebar')
    expect(aside).not.toBeNull()
    const root = aside!.parentElement as HTMLElement
    expect(root.className).toContain('h-[100dvh]')
    expect(root.className).not.toContain('min-h-[1024px]')
  })

  it('sidebar is a vertical flex column whose height follows the viewport', () => {
    render(<MemoryRouter initialEntries={['/dashboard']}><AppShell role="kasir" userName="Kasir Pagi" branch="Cabang Plaju" onLogout={vi.fn()} /></MemoryRouter>)
    const aside = document.getElementById('app-sidebar')!
    expect(aside.className).toContain('flex')
    expect(aside.className).toContain('flex-col')
    expect(aside.className).toContain('h-full')
    expect(aside.className).not.toContain('min-h-[1024px]')
  })

  it('navigation area scrolls independently and never shrinks below zero', () => {
    render(<MemoryRouter initialEntries={['/dashboard']}><AppShell role="kasir" userName="Kasir Pagi" branch="Cabang Plaju" onLogout={vi.fn()} /></MemoryRouter>)
    const nav = screen.getByLabelText('Navigasi')
    expect(nav.className).toContain('overflow-y-auto')
    expect(nav.className).toContain('min-h-0')
    expect(nav.className).toContain('flex-1')
  })

  it('Keluar footer stays outside the scrolling nav and does not shrink', () => {
    render(<MemoryRouter initialEntries={['/owner/dashboard']}><AppShell role="owner" userName="Oni" branch="Cabang Plaju" onLogout={vi.fn()} /></MemoryRouter>)
    const keluar = screen.getByRole('button', { name: /^keluar$/i })
    expect(keluar).not.toBeNull()
    // Keluar is not inside the scrolling navigation area.
    expect(keluar.closest('nav')).toBeNull()
    // Keluar lives in a non-shrinking footer.
    const footer = keluar.closest('div[class*="shrink-0"]')
    expect(footer).not.toBeNull()
    expect(footer!.className).toContain('shrink-0')
  })

  it('does not expose internal SCR identifier in the shell', () => {
    render(<MemoryRouter initialEntries={['/dashboard']}><AppShell role="kasir" userName="Kasir Pagi" branch="Cabang Plaju" onLogout={vi.fn()} /></MemoryRouter>)
    expect(screen.queryByText(/SCR-/)).not.toBeInTheDocument()
  })

  it('hides the unavailable Riwayat (Segera) menu for owners', () => {
    render(<MemoryRouter initialEntries={['/owner/dashboard']}><AppShell role="owner" userName="Oni" branch="Cabang Plaju" onLogout={vi.fn()} /></MemoryRouter>)
    expect(screen.queryByText('Riwayat (Segera)')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^Riwayat$/ })).not.toBeInTheDocument()
  })
})
