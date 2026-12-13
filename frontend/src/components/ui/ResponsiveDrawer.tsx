import type { ReactNode } from 'react'
import { DialogSurface } from './DialogSurface'
export function ResponsiveDrawer({ isOpen, onClose, children }: { isOpen: boolean; onClose: () => void; children: ReactNode }) {
  return isOpen ? <DialogSurface drawer label="Menu navigasi" onClose={onClose}>{children}</DialogSurface> : null
}
