import { cn } from "@/lib/utils";

/* ──────────────────────────────────────────────────────────────
 * Skeleton primitives — reusable, content-shaped loading states.
 * Use these instead of raw CircleNotch spinners for data sections.
 * ─────────────────────────────────────────────────────────────── */

/** Generic shimmering bar */
export function Skeleton({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("animate-pulse rounded bg-muted", className)}
      {...props}
    />
  );
}

/** Stat card skeleton (matches the 2-line stat cards on the dashboard) */
export function StatSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn("space-y-3", className)}>
      <Skeleton className="h-8 w-2/3" />
      <Skeleton className="h-4 w-1/3" />
    </div>
  );
}

/** Card skeleton with optional lines (for strategy cards, news cards, etc.) */
export function CardSkeleton({
  lines = 3,
  className,
}: {
  lines?: number;
  className?: string;
}) {
  return (
    <div className={cn("card p-6 space-y-4", className)}>
      <Skeleton className="h-6 w-3/4" />
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton
          key={i}
          className={cn("h-4", i === lines - 1 ? "w-1/2" : "w-full")}
        />
      ))}
    </div>
  );
}

/** Table row skeleton (matches a typical 6-column data table) */
export function TableRowSkeleton({
  columns = 6,
  rows = 5,
  className,
}: {
  columns?: number;
  rows?: number;
  className?: string;
}) {
  return (
    <div className={cn("animate-pulse divide-y divide-border", className)}>
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="flex items-center gap-4 py-3 px-4">
          {Array.from({ length: columns }).map((_, c) => (
            <Skeleton
              key={c}
              className={cn(
                "h-4",
                c === 0 ? "w-24" : "w-16",
                "flex-shrink-0"
              )}
            />
          ))}
        </div>
      ))}
    </div>
  );
}

/** News / article list skeleton */
export function NewsItemSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="space-y-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="flex gap-3 animate-pulse">
          <Skeleton className="w-10 h-10 rounded-lg flex-shrink-0" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-3 w-2/3" />
          </div>
        </div>
      ))}
    </div>
  );
}
