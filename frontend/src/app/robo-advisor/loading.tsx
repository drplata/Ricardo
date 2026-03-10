export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-44 bg-muted rounded animate-pulse" />

      {/* Regime card */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="flex items-center justify-between">
          <div className="h-6 w-40 bg-muted rounded" />
          <div className="h-6 w-24 bg-muted rounded-full" />
        </div>
        <div className="h-4 w-full bg-muted rounded" />
        <div className="h-3 w-2/3 bg-muted rounded" />
      </div>

      {/* Allocation charts row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {Array.from({ length: 2 }).map((_, i) => (
          <div key={i} className="bg-card border border-border rounded-lg p-6 animate-pulse">
            <div className="h-5 w-36 bg-muted rounded mb-4" />
            <div className="h-48 w-48 mx-auto bg-muted rounded-full" />
          </div>
        ))}
      </div>

      {/* Performance chart */}
      <div className="bg-card border border-border rounded-lg p-6 animate-pulse">
        <div className="h-5 w-40 bg-muted rounded mb-4" />
        <div className="h-64 bg-muted rounded" />
      </div>

      {/* Regime history timeline */}
      <div className="bg-card border border-border rounded-lg p-6 animate-pulse">
        <div className="h-5 w-36 bg-muted rounded mb-4" />
        <div className="h-32 bg-muted rounded" />
      </div>
    </div>
  );
}
