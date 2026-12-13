import { useId, type ReactNode } from 'react'
import { DialogSurface } from './DialogSurface'

interface ModalProps { 'data-testid'?: string; isOpen: boolean; onClose: () => void; title: string; titleId?: string; describedBy?: string; children: ReactNode; className?: string }
export function Modal({ 'data-testid': testId, isOpen, onClose, title, titleId, describedBy, children, className }: ModalProps) {
  const id = useId()
  if (!isOpen) return null
  return <DialogSurface onClose={onClose} labelledBy={titleId || id} describedBy={describedBy} className={className} data-testid={testId}>
    <h2 id={titleId || id} className="font-title text-title-lg text-on-surface">{title}</h2>{children}
  </DialogSurface>
}
