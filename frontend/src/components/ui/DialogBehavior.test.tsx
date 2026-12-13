import { useState } from 'react'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { ConfirmationDialog } from './ConfirmationDialog'
import { ResponsiveDrawer } from './ResponsiveDrawer'

it('names the confirmation, focuses cancel, contains Tab, and restores focus on Escape', () => {
  function Example() {
    const [open, setOpen] = useState(false)
    return <><button onClick={() => setOpen(true)}>Keluar</button><ConfirmationDialog isOpen={open} title="Konfirmasi keluar" message="Akhiri sesi ini?" cancelLabel="Batal" confirmLabel="Ya, keluar" onCancel={() => setOpen(false)} onConfirm={() => setOpen(false)} /></>
  }
  render(<Example />)
  const trigger = screen.getByRole('button', { name: 'Keluar' }); trigger.focus(); fireEvent.click(trigger)
  const dialog = screen.getByRole('dialog', { name: 'Konfirmasi keluar' })
  expect(dialog).toHaveAccessibleDescription('Akhiri sesi ini?')
  expect(within(dialog).getByText('Batal')).toHaveFocus()
  fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
  expect(within(dialog).getByText('Ya, keluar')).toHaveFocus()
  fireEvent.keyDown(document, { key: 'Tab' }); expect(within(dialog).getByText('Batal')).toHaveFocus()
  fireEvent.keyDown(document, { key: 'Escape' }); expect(trigger).toHaveFocus()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

it('opens the drawer as a named dialog; only backdrop clicks dismiss it', () => {
  function Menu() {
    const [open, setOpen] = useState(false)
    return <><button onClick={() => setOpen(true)}>Menu</button><ResponsiveDrawer isOpen={open} onClose={() => setOpen(false)}><button>Dashboard</button></ResponsiveDrawer></>
  }
  render(<Menu />)
  const trigger = screen.getByText('Menu'); trigger.focus(); fireEvent.click(trigger)
  const dialog = screen.getByRole('dialog', { name: 'Menu navigasi' })
  expect(within(dialog).getByText('Dashboard')).toHaveFocus(); fireEvent.click(dialog)
  expect(dialog).toBeInTheDocument(); fireEvent.click(dialog.parentElement!); expect(trigger).toHaveFocus()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})
