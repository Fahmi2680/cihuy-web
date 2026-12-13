/**
 * EmptyState component — Stitch design system.
 * Empty state with icon, title, and optional description.
 */

interface EmptyStateProps {
  icon: string;
  title: string;
  description?: string;
  className?: string;
}

export function EmptyState({
  icon,
  title,
  description,
  className = '',
}: EmptyStateProps) {
  return (
    <div className={`p-gutter-xl flex-col items-center justify-center text-center gap-gutter-sm ${className}`}>
      <div className="w-12 h-12 rounded-full bg-surface-container-low flex items-center justify-center text-outline">
        <span className="material-symbols-outlined text-[24px]" aria-hidden="true">
          {icon}
        </span>
      </div>
      <h4 className="font-title text-title-md text-on-surface">{title}</h4>
      {description && <p className="font-body text-body-sm text-on-surface-variant max-w-sm">{description}</p>}
    </div>
  );
}
