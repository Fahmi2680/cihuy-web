/**
 * Button component — Stitch design system.
 * Variants: primary, secondary, outline, danger, ghost.
 * Sizes: default (min-h-[44px] touch target), sm, lg.
 */

import type { ButtonHTMLAttributes } from 'react'
import { forwardRef } from 'react'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'outline' | 'danger' | 'ghost'
  size?: 'default' | 'sm' | 'lg'
  loading?: boolean
}

const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className = '', variant = 'primary', size = 'default', loading, disabled, children, ...props }, ref) => {
    const base = 'inline-flex items-center justify-center gap-gutter-sm font-label rounded transition-colors duration-state-change disabled:opacity-70 disabled:cursor-not-allowed focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary'

    const variants = {
      primary: 'bg-primary text-on-primary hover:bg-primary-hover',
      secondary: 'bg-surface-container-lowest text-on-surface border border-border-outline-variant hover:bg-surface-container-low',
      outline: 'border border-border-outline-variant text-on-surface hover:bg-surface-container-low',
      danger: 'bg-error text-on-error hover:bg-error-container/20',
      ghost: 'text-on-surface-variant hover:bg-surface-container-low',
    }

    const sizes = {
      default: 'min-h-[44px] px-gutter-lg py-gutter-sm text-label-lg',
      sm: 'min-h-[36px] px-gutter-md py-gutter-xs text-label-md',
      lg: 'min-h-[48px] px-gutter-xl py-gutter-sm text-label-lg',
    }

    return (
      <button
        ref={ref}
        className={`${base} ${variants[variant]} ${sizes[size]} ${className}`}
        disabled={disabled || loading}
        {...props}
      >
        {loading && (
          <span className="w-4 h-4 border-2 border-current border-t-transparent rounded-full animate-spin" aria-hidden="true" />
        )}
        {children}
      </button>
    );
  }
)

Button.displayName = 'Button'

export default Button
