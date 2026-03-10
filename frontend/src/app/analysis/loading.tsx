export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-44 bg-muted rounded animate-pulse" />

      {/* Search bar */}
      <div className="h-11 w-full max-w-md bg-muted rounded-lg animate-pulse" />

      {/* Fundamental data cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="bg-card border border-border rounded-lg p-6 space-y-3 animate-pulse">
            <div className="h-4 w-28 bg-muted rounded" />
            <div className="h-7 w-24 bg-muted rounded" />
            <div className="h-3 w-20 bg-muted rounded" />
          </div>
        ))}
      </div>

      {/* Valuation chart area */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-36 bg-muted rounded" />
        <div className="h-64 bg-muted rounded" />
      </div>
    </div>
  );
}
