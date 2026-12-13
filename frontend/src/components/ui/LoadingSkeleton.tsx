/**
 * LoadingSkeleton component — Stitch design system.
 * Placeholder skeleton for loading states.
 */

interface LoadingSkeletonProps {
  width?: string | number;
  height?: string | number;
  rows?: number;
  className?: string;
}

export function LoadingSkeleton({
  width = '100%',
  height = '16px',
  rows = 1,
  className = '',
}: LoadingSkeletonProps) {
  return (
    <div className={`flex flex-col gap-gutter-sm ${className}`}>
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className={`rounded-sm bg-surface-container animate-pulse`}
          style={{ width, height }}
        />
      ))}
    </div>
  );
}
