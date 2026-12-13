/**
 * Alert component — Stitch design system.
 * Variants: error, warning, info, success.
 * Dismissible optional.
 */

import { useState } from 'react';

interface AlertProps {
  title: string;
  message?: string;
  variant?: 'error' | 'warning' | 'info' | 'success';
  dismissible?: boolean;
  onDismiss?: () => void;
  icon?: string;
}

export function Alert({
  title,
  message,
  variant = 'error',
  dismissible = false,
  onDismiss,
  icon,
}: AlertProps) {
  const [visible, setVisible] = useState(true);

  if (!visible) return null;

  const variants = {
    error: {
      bg: 'bg-error-container',
      text: 'text-on-error-container',
      border: 'border-border-outline-variant',
      icon: 'error',
    },
    warning: {
      bg: 'bg-warning-container',
      text: 'text-on-warning-container',
      border: 'border-border-outline-variant',
      icon: 'warning',
    },
    info: {
      bg: 'bg-info-container',
      text: 'text-on-info-container',
      border: 'border-border-outline-variant',
      icon: 'info',
    },
    success: {
      bg: 'bg-success-container',
      text: 'text-on-success-container',
      border: 'border-border-outline-variant',
      icon: 'check_circle',
    },
  };

  const v = variants[variant];

  return (
    <div role="alert" className={`flex items-start justify-between gap-gutter-sm p-gutter-md rounded-md ${v.bg} ${v.text} ${v.border}`}>
      <div className="flex-1 min-w-0 flex flex-col gap-gutter-xs">
        <span className={`material-symbols-outlined text-[20px] shrink-0 mt-0.5`} aria-hidden="true">
          {icon || v.icon}
        </span>
        <div className="flex flex-col gap-gutter-xs">
          <p className="font-label text-label-lg">{title}</p>
          {message && <p className="font-body text-body-sm">{message}</p>}
        </div>
      </div>
      {dismissible && onDismiss && (
        <button
          type="button"
          onClick={() => { setVisible(false); onDismiss(); }}
          data-testid="alert-dismiss-button"
          className="shrink-0 flex items-start justify-center min-w-[44px] min-h-[44px] p-gutter-xs text-current hover:opacity-70 rounded"
          aria-label="Tutup peringatan"
        >
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
            close
          </span>
        </button>
      )}
    </div>
  );
}
