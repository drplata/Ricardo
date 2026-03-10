export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header with title + create button */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="h-8 w-8 bg-muted rounded animate-pulse" />
          <div className="h-8 w-32 bg-muted rounded animate-pulse" />
        </div>
        <div className="h-10 w-36 bg-muted rounded animate-pulse" />
      </div>

      {/* Tab bar */}
      <div className="flex gap-2">
        <div className="h-10 w-28 bg-muted rounded-full animate-pulse" />
        <div className="h-10 w-28 bg-muted rounded-full animate-pulse" />
      </div>

      {/* Filter bar */}
      <div className="flex gap-3">
        <div className="h-10 w-32 bg-muted rounded animate-pulse" />
        <div className="h-10 w-48 bg-muted rounded animate-pulse" />
      </div>

      {/* Signal cards grid */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <div
            key={i}
            className="bg-card border border-border rounded-lg p-5 space-y-3 animate-pulse"
          >
            <div className="flex items-center justify-between">
              <div className="h-6 w-16 bg-muted rounded" />
              <div className="h-6 w-14 bg-muted rounded-full" />
            </div>
            <div className="space-y-2">
              <div className="h-4 w-full bg-muted rounded" />
              <div className="h-4 w-3/4 bg-muted rounded" />
            </div>
            <div className="flex items-center gap-3">
              <div className="h-4 w-20 bg-muted rounded" />
              <div className="h-4 w-16 bg-muted rounded" />
              <div className="h-4 w-12 bg-muted rounded" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
