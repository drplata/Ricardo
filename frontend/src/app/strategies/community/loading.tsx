export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-56 bg-muted rounded animate-pulse" />

      {/* Search & filters */}
      <div className="flex flex-wrap gap-3 animate-pulse">
        <div className="h-10 w-64 bg-muted rounded-lg" />
        <div className="h-10 w-28 bg-muted rounded-lg" />
        <div className="h-10 w-28 bg-muted rounded-lg" />
      </div>

      {/* Community strategy cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {Array.from({ length: 6 }).map((_, i) => (
          <div
            key={i}
            className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse"
          >
            <div className="flex items-center gap-3">
              <div className="h-8 w-8 bg-muted rounded-full" />
              <div className="h-4 w-24 bg-muted rounded" />
            </div>
            <div className="h-5 w-36 bg-muted rounded" />
            <div className="space-y-2">
              <div className="h-4 w-full bg-muted rounded" />
              <div className="h-4 w-3/4 bg-muted rounded" />
            </div>
            <div className="flex justify-between pt-2">
              <div className="h-4 w-20 bg-muted rounded" />
              <div className="h-4 w-16 bg-muted rounded" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
