export default function Loading() {
  return (
    <div className="w-full max-w-5xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-60 bg-muted rounded animate-pulse" />

      {/* Strategy detail card */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="flex items-center gap-4">
          <div className="h-12 w-12 bg-muted rounded-full" />
          <div className="space-y-2">
            <div className="h-5 w-48 bg-muted rounded" />
            <div className="h-3 w-32 bg-muted rounded" />
          </div>
        </div>
        <div className="h-4 w-full bg-muted rounded" />
        <div className="h-4 w-3/4 bg-muted rounded" />
      </div>

      {/* Performance chart */}
      <div className="bg-card border border-border rounded-lg p-6 animate-pulse">
        <div className="h-5 w-36 bg-muted rounded mb-4" />
        <div className="h-64 bg-muted rounded" />
      </div>

      {/* Parameters table */}
      <div className="bg-card border border-border rounded-lg p-6 animate-pulse">
        <div className="h-5 w-28 bg-muted rounded mb-4" />
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="flex items-center gap-4 py-3">
            <div className="h-4 w-32 bg-muted rounded" />
            <div className="h-4 w-24 bg-muted rounded" />
          </div>
        ))}
      </div>
    </div>
  );
}
