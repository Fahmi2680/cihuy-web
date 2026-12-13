/**
 * StatusBadge component — Stitch design system.
 * Variants: success, warning, error, info, neutral.
 */

interface StatusBadgeProps {
  children: string;
  variant?: 'success' | 'warning' | 'error' | 'info' | 'neutral';
}

export function StatusBadge({ children, variant = 'neutral' }: StatusBadgeProps) {
  const variants = {
    success: 'bg-success-container text-on-success-container',
    warning: 'bg-warning-container text-on-warning-container',
    error: 'bg-error-container text-on-error-container',
    info: 'bg-info-container text-on-info-container',
    neutral: 'bg-surface-container-low border border-border-outline-variant text-on-surface-variant',
  };

  return (
    <span className={`inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full font-label text-label-md ${variants[variant]}`}>
      {children}
    </span>
  );
}
