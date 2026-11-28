export interface LoadingSkeletonProps {
  lines?: number;
  showHeader?: boolean;
  className?: string;
}

export function LoadingSkeleton({
  lines = 3,
  showHeader = true,
  className = "",
}: LoadingSkeletonProps) {
  return (
    <div
      role="status"
      aria-label="Loading content"
      className={`animate-pulse rounded-lg border border-border bg-surface p-5 shadow-sm ${className}`}
    >
      {showHeader ? (
        <div className="mb-4 flex items-center justify-between gap-4">
          <div className="h-5 w-40 rounded-sm bg-subtle" />
          <div className="h-5 w-20 rounded-full bg-subtle" />
        </div>
      ) : null}
      <div className="space-y-2.5">
        {Array.from({ length: lines }).map((_, idx) => (
          <div
            key={idx}
            className={`h-3.5 rounded-sm bg-subtle ${
              idx === lines - 1 ? "w-2/3" : "w-full"
            }`}
          />
        ))}
      </div>
      <span className="sr-only">Loading...</span>
    </div>
  );
}
