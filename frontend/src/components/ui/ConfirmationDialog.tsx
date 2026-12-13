import { useId } from 'react'
import Button from './Button'
import { Modal } from './Modal'
interface Props {
  'data-testid'?: string; isOpen: boolean; onConfirm: () => void; onCancel: () => void; title: string; message: string;
  confirmLabel: string; cancelLabel: string; confirmVariant?: 'primary' | 'danger' | 'ghost';
  titleId?: string; messageId?: string; error?: string; pending?: boolean
}
export function ConfirmationDialog({ 'data-testid': testId, isOpen, onConfirm, onCancel, title, message, confirmLabel, cancelLabel, confirmVariant = 'primary', titleId, messageId, error, pending }: Props) {
  const id = useId()
  return <Modal isOpen={isOpen} title={title} titleId={titleId} describedBy={messageId || id} onClose={() => { if (!pending) onCancel() }} data-testid={testId}>
    <p id={messageId || id} className="text-body-md text-on-surface-variant">{message}</p>
    {error && <p role="alert" className="rounded bg-error-container p-gutter-sm text-on-error-container">{error}</p>}
    <div className="flex flex-col sm:flex-row gap-gutter-sm justify-end">
      <Button type="button" variant="ghost" disabled={pending} onClick={onCancel}>{cancelLabel}</Button>
      <Button type="button" variant={confirmVariant} loading={pending} onClick={onConfirm}>{confirmLabel}</Button>
    </div>
  </Modal>
}
