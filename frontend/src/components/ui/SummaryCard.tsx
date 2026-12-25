/**
 * SummaryCard component — Stitch design system.
 * Elevated card with label, value (headline), icon, and subtext.
 */

interface SummaryCardProps {
  label: string;
  value: string;
  icon?: string;
  subtext?: string;
  variant?: 'default' | 'success' | 'info' | 'warning';
}

export function SummaryCard({
  label,
  value,
  icon,
  subtext,
  variant = 'default',
}: SummaryCardProps) {
  const iconColor = {
    default: 'text-primary',
    success: 'text-success',
    info: 'text-info',
    warning: 'text-warning',
  }[variant];

  return (
    <article className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-sm">
      <header className="flex items-center justify-between gap-gutter-sm">
        <span className="font-label text-label-md text-on-surface-variant">{label}</span>
        {icon && (
          <span className={`material-symbols-outlined text-[20px] ${iconColor}`} aria-hidden="true">
            {icon}
          </span>
        )}
      </header>
      <p className="font-headline text-headline-lg text-on-surface tabular-nums">{value}</p>
      {subtext && (
        <p className="font-body text-body-sm text-on-surface-variant tabular-nums min-w-0 max-w-full break-words whitespace-normal">{subtext}</p>
      )}
    </article>
  );
}
