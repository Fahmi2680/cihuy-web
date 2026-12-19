import { useId, type ReactNode } from 'react'
import Button from './Button'
import { DialogSurface } from './DialogSurface'

interface ModalProps {
  'data-testid'?: string
  isOpen: boolean
  onClose: () => void
  title: string
  titleId?: string
  describedBy?: string
  children: ReactNode
  className?: string
  showCloseButton?: boolean
}
export function Modal({ 'data-testid': testId, isOpen, onClose, title, titleId, describedBy, children, className, showCloseButton = false }: ModalProps) {
  const id = useId()
  if (!isOpen) return null
  return <DialogSurface onClose={onClose} labelledBy={titleId || id} describedBy={describedBy} className={className} data-testid={testId}>
    <div className="flex items-start justify-between gap-gutter-sm">
      <h2 id={titleId || id} className="min-w-0 font-title text-title-lg text-on-surface">{title}</h2>
      {showCloseButton && (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="shrink-0"
          onClick={onClose}
          aria-label="Tutup modal"
          data-testid="modal-close-x"
        >
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">close</span>
        </Button>
      )}
    </div>
    {children}
  </DialogSurface>
}
