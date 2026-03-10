export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-8">
      {/* Header */}
      <div className="flex items-center gap-3 animate-pulse">
        <div className="h-12 w-12 bg-muted rounded-lg" />
        <div className="space-y-2">
          <div className="h-8 w-40 bg-muted rounded" />
          <div className="h-4 w-64 bg-muted rounded" />
        </div>
      </div>

      {/* Portfolio selector */}
      <div className="bg-card border border-border rounded-lg p-4 animate-pulse">
        <div className="h-10 w-full max-w-xs bg-muted rounded" />
      </div>

      {/* Scenario tabs */}
      <div className="flex gap-2 animate-pulse">
        <div className="h-10 w-40 bg-muted rounded" />
        <div className="h-10 w-36 bg-muted rounded" />
        <div className="h-10 w-36 bg-muted rounded" />
      </div>

      {/* Scenario cards grid */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-44 bg-muted rounded" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div
              key={i}
              className="border border-border rounded-lg p-4 space-y-3"
            >
              <div className="h-10 w-10 bg-muted rounded" />
              <div className="h-5 w-28 bg-muted rounded" />
              <div className="h-4 w-full bg-muted rounded" />
              <div className="h-4 w-3/4 bg-muted rounded" />
              <div className="h-6 w-20 bg-muted rounded-full" />
            </div>
          ))}
        </div>
      </div>

      {/* Run button */}
      <div className="h-12 w-full max-w-xs mx-auto bg-muted rounded animate-pulse" />
    </div>
  );
}
