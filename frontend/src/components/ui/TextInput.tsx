/**
 * TextInput component — Stitch design system.
 * Label + input with icon, focus states, error states.
 */

import type { InputHTMLAttributes } from 'react'
import { forwardRef } from 'react';

interface TextInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  placeholder?: string;
  icon?: string;
  error?: boolean;
  required?: boolean;
}

const TextInput = forwardRef<HTMLInputElement, TextInputProps>(
  ({ className = '', label, placeholder, icon, error = false, required = false, ...props }, ref) => {
    return (
      <div className="w-full flex flex-col gap-gutter-xs">
        {label && (
          <label className="font-label text-label-md text-on-surface" htmlFor={props.id}>
            {label}{required && <span className="text-error" aria-hidden="true">*</span>}
          </label>
        )}
        <div className="relative flex items-center">
          {icon && (
            <span className="material-symbols-outlined text-[20px] text-outline absolute left-gutter-md pointer-events-none" aria-hidden="true">
              {icon}
            </span>
          )}
          <input
            ref={ref}
            id={props.id}
            className={`w-full min-h-[44px] pl-[44px] pr-gutter-md py-gutter-sm rounded bg-surface-lowest border border-${error ? 'error' : 'border-outline-variant'} text-body-md text-on-surface placeholder:text-outline focus:border-primary focus:ring-1 focus:ring-primary ${error ? 'border-error' : ''} ${className}`}
            placeholder={placeholder}
            required={required}
            {...props}
          />
        </div>
      </div>
    );
  }
);

TextInput.displayName = 'TextInput';

export default TextInput;
