/**
 * FormField component — Stitch design system.
 * Wrapper for label + input + error message.
 */

import type { ReactNode } from 'react';

interface FormFieldProps {
  label?: string;
  error?: string;
  required?: boolean;
  children: ReactNode;
}

export function FormField({ label, error, required = false, children }: FormFieldProps) {
  return (
    <div className="flex min-w-0 flex-col gap-gutter-xs">
      {label && (
        <label className="font-label text-label-md text-on-surface" htmlFor={undefined}>
          {label}{required && <span className="text-error">*</span>}
        </label>
      )}
      <div className={`relative min-w-0 ${error ? 'border-error' : ''}`}>{children}</div>
      {error && (
        <p className="font-body text-body-sm text-error">
          <span className="material-symbols-outlined text-[16px] shrink-0 mt-0.5" aria-hidden="true">
            error
          </span>
          {error}
        </p>
      )}
    </div>
  );
}
