/**
 * Header — Stitch design system.
 * Sticky top contextual header with menu toggle, branch badge, shift status.
 */

import { useShiftStatus } from '@/features/f3/ShiftStatusProvider'

interface HeaderProps {
  title: string;
  subtitle?: string;
  onMenuToggle: () => void;
}

export function Header({
  title,
  subtitle,
  onMenuToggle,
}: HeaderProps) {
  const { status } = useShiftStatus()
  const statusConfig = {
    loading: {
      badge: 'bg-surface-container-low text-on-surface-variant',
      dot: 'bg-outline',
      label: 'Memuat Shift...',
    },
    active: {
      badge: 'bg-success-container text-on-success-container',
      dot: 'bg-success',
      label: 'Shift Aktif',
    },
    none: {
      badge: 'bg-warning-container text-on-warning-container',
      dot: 'bg-warning',
      label: 'Belum Ada Shift Aktif',
    },
    other: {
      badge: 'bg-info-container text-on-info-container',
      dot: 'bg-info',
      label: 'Operator Lain',
    },
    unavailable: {
      badge: 'bg-error-container text-on-error-container',
      dot: 'bg-error',
      label: 'Server Tidak Dijangkau',
    },
    expired: {
      badge: 'bg-error-container text-on-error-container',
      dot: 'bg-error',
      label: 'Sesi Berakhir',
    },
  };

  // The provider reports 'own' for the signed-in cashier/owner; the badge
  // uses the same active treatment as the legacy 'active' status.
  const statusKey = status === 'own' ? 'active' : status
  const s = statusConfig[statusKey]

  return (
    <header
      className="sticky top-0 z-30 bg-surface-lowest border-b border-border-outline-variant px-gutter-md lg:px-gutter-xl min-h-[64px] flex items-center justify-between gap-gutter-md"
    >
      <div className="flex items-center gap-gutter-sm min-w-0">
        <button
          type="button"
          onClick={onMenuToggle}
          aria-label="Buka menu navigasi"
          className="lg:hidden inline-flex items-center justify-center shrink-0 w-[40px] h-[40px] rounded border border-border-outline-variant text-on-surface-variant hover:bg-surface-container-low"
        >
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
            menu
          </span>
        </button>
        <div className="flex flex-col min-w-0">
          <h1
                      className="font-title text-title-md sm:text-title-lg text-on-surface max-w-full min-w-0 break-words"
                      title={title}
                    >
                      {title}
                    </h1>
          {subtitle && <p className="font-body text-body-sm text-on-surface-variant tabular-nums truncate">{subtitle}</p>}
        </div>
      </div>

      <div className="flex items-center gap-gutter-sm shrink-0">
        <span className="hidden sm:inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full bg-surface-container-low border border-border-outline-variant text-on-surface-variant">
          <span className="material-symbols-outlined text-[16px] text-primary" aria-hidden="true">
            storefront
          </span>
          <span data-design-text-token="label-md" className="font-label text-label-md">
            Cabang Plaju
          </span>
        </span>
        <span data-component-id="badge-success" data-component-type="badge" data-component-variant="success" role="status" className={`inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full ${s.badge}`}>
          <span className={`w-2 h-2 rounded-full ${s.dot}`} aria-hidden="true"></span>
          <span data-design-text-token="label-md" className="font-label text-label-md">
            {s.label}
          </span>
        </span>
      </div>
    </header>
  );
}
