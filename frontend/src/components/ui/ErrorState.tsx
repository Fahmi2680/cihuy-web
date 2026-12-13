/**
 * ErrorState component — Stitch design system.
 * Error state with optional retry action.
 */

interface ErrorStateProps {
  title: string;
  description?: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

export function ErrorState({
  title,
  description,
  onRetry,
  retryLabel = 'Coba Lagi',
  className = '',
}: ErrorStateProps) {
  return (
    <div className={`p-gutter-xl flex-col items-center justify-center text-center gap-gutter-md ${className}`}>
      <div className="w-12 h-12 rounded-full bg-error-container text-on-error-container flex items-center justify-center">
        <span className="material-symbols-outlined text-[24px]" aria-hidden="true">
          error
        </span>
      </div>
      <h4 className="font-title text-title-md text-on-surface">{title}</h4>
      {description && <p className="font-body text-body-sm text-on-surface-variant max-w-sm">{description}</p>}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center justify-center gap-gutter-sm min-h-[44px] px-gutter-lg py-gutter-sm rounded bg-primary text-on-primary hover:bg-primary-hover font-label text-label-lg"
        >
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
            refresh
          </span>
          {retryLabel}
        </button>
      )}
    </div>
  );
}
