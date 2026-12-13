/**
 * PasswordInput component — Stitch design system.
 * Password field with visibility toggle.
 */

import { useState } from 'react'

interface PasswordInputProps {
  label?: string;
  placeholder?: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
}

export function PasswordInput({
  label = 'Kata Sandi',
  placeholder = 'Masukkan kata sandi',
  value,
  onChange,
  required = false,
}: PasswordInputProps) {
  const [visible, setVisible] = useState(false);
  const inputId = 'kata-sandi-input';

  return (
    <div className="w-full flex flex-col gap-gutter-xs">
      {label && (
        <label htmlFor={inputId} className="font-label text-label-md text-on-surface">
          {label}{required && <span className="text-error" aria-hidden="true">*</span>}
        </label>
      )}
      <div className="relative flex items-center">
        <span className="material-symbols-outlined text-[20px] text-outline absolute left-gutter-md pointer-events-none" aria-hidden="true">
          lock
        </span>
        <input
          id={inputId}
          type={visible ? 'text' : 'password'}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete="current-password"
          placeholder={placeholder}
          required={required}
          className="w-full min-h-[44px] pl-[44px] pr-[44px] py-gutter-sm rounded bg-surface-lowest border border-border-outline-variant text-body-md text-on-surface placeholder:text-outline focus:border-primary focus:ring-1 focus:ring-primary"
        />
        <button
          type="button"
          onClick={() => setVisible(!visible)}
          aria-label={visible ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi'}
          className="absolute right-gutter-sm p-gutter-xs text-outline hover:text-on-surface rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
        >
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
            {visible ? 'visibility_off' : 'visibility'}
          </span>
        </button>
      </div>
    </div>
  );
}
