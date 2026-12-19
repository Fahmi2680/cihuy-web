import { useLayoutEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

interface Props {
  children: ReactNode
  onClose: () => void
  label?: string
  labelledBy?: string
  describedBy?: string
  drawer?: boolean
  className?: string
  'data-testid'?: string
}

/** Mount only while open. Both confirmation and drawer use this focus boundary. */
export function DialogSurface({ children, onClose, label, labelledBy, describedBy, drawer, className = '', 'data-testid': testId }: Props) {
  const panel = useRef<HTMLDivElement>(null)
  const close = useRef(onClose)
  useLayoutEffect(() => { close.current = onClose }, [onClose])
  useLayoutEffect(() => {
    const el = panel.current!
    const trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const background = Array.from(document.body.children).filter((node): node is HTMLElement => node instanceof HTMLElement && node !== el.parentElement && !node.inert)
    background.forEach(node => { node.inert = true })
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const targets = () => Array.from(el.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]')).filter(node => !node.closest('[hidden],[inert]') && getComputedStyle(node).display !== 'none')
    const focusFirst = () => (targets()[0] || el).focus()
    const keydown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.preventDefault(); close.current(); return }
      if (event.key !== 'Tab') return
      const nodes = targets(), first = nodes[0], last = nodes[nodes.length - 1]
      if (!first || !nodes.some(node => node === document.activeElement) || (event.shiftKey ? document.activeElement === first : document.activeElement === last)) {
        event.preventDefault(); ((event.shiftKey ? last : first) || el).focus()
      }
    }
    const contain = (event: FocusEvent) => { if (event.target instanceof Node && !el.contains(event.target)) focusFirst() }
    focusFirst(); document.addEventListener('keydown', keydown); document.addEventListener('focusin', contain)
    return () => {
      document.removeEventListener('keydown', keydown); document.removeEventListener('focusin', contain)
      background.forEach(node => { node.inert = false }); document.body.style.overflow = previousOverflow
      if (trigger?.isConnected) trigger.focus()
    }
  }, [])
  return createPortal(<div className={`fixed inset-0 z-50 flex bg-on-surface/40 ${drawer ? '' : 'items-center justify-center p-gutter-md'}`} data-testid={testId} onClick={event => { if (event.target === event.currentTarget) onClose() }}>
    <div ref={panel} role="dialog" aria-modal="true" aria-label={label} aria-labelledby={labelledBy} aria-describedby={describedBy} tabIndex={-1}
    className={`bg-surface-lowest overflow-y-auto ${drawer ? 'w-[260px] max-w-full h-full flex flex-col border-r border-border-outline-variant' : `max-h-full ${className.split(/\s+/).some((item) => item.startsWith('max-w-')) ? '' : 'max-w-md'} w-full rounded-lg p-gutter-lg shadow-lg flex flex-col gap-gutter-md`} ${className}`}>{children}</div>
  </div>, document.body)
}
