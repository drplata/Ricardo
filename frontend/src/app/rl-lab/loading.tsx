export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-32 bg-muted rounded animate-pulse" />

      {/* Config panel */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-44 bg-muted rounded" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="space-y-2">
              <div className="h-3 w-24 bg-muted rounded" />
              <div className="h-10 bg-muted rounded-lg" />
            </div>
          ))}
        </div>
      </div>

      {/* Training progress */}
      <div className="bg-card border border-border rounded-lg p-6 animate-pulse">
        <div className="h-5 w-40 bg-muted rounded mb-4" />
        <div className="h-48 bg-muted rounded" />
      </div>

      {/* Results cards */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {Array.from({ length: 2 }).map((_, i) => (
          <div key={i} className="bg-card border border-border rounded-lg p-6 animate-pulse">
            <div className="h-5 w-36 bg-muted rounded mb-4" />
            <div className="h-64 bg-muted rounded" />
          </div>
        ))}
      </div>
    </div>
  );
}
