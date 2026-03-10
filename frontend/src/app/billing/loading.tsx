export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-28 bg-muted rounded animate-pulse" />

      {/* Plan cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
            <div className="h-5 w-24 bg-muted rounded" />
            <div className="h-8 w-28 bg-muted rounded" />
            <div className="space-y-2">
              <div className="h-4 w-full bg-muted rounded" />
              <div className="h-4 w-full bg-muted rounded" />
              <div className="h-4 w-3/4 bg-muted rounded" />
            </div>
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
        ))}
      </div>

      {/* Usage stats */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="bg-card border border-border rounded-lg p-6 space-y-3 animate-pulse">
            <div className="h-4 w-24 bg-muted rounded" />
            <div className="h-7 w-20 bg-muted rounded" />
          </div>
        ))}
      </div>

      {/* Invoice table */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-28 bg-muted rounded" />
        <div className="space-y-3">
          <div className="h-10 w-full bg-muted rounded" />
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-12 w-full bg-muted rounded" />
          ))}
        </div>
      </div>
    </div>
  );
}
