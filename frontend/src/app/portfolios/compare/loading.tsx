export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-56 bg-muted rounded animate-pulse" />

      {/* Portfolio selector */}
      <div className="flex gap-3 flex-wrap">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="h-10 w-40 bg-muted rounded-lg animate-pulse" />
        ))}
        <div className="h-10 w-28 bg-muted rounded-lg animate-pulse" />
      </div>

      {/* Side-by-side metrics */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-36 bg-muted rounded" />
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="flex items-center gap-6">
            <div className="h-4 w-32 bg-muted rounded" />
            <div className="h-4 w-24 bg-muted rounded" />
            <div className="h-4 w-24 bg-muted rounded" />
          </div>
        ))}
      </div>

      {/* Overlap chart */}
      <div className="bg-card border border-border rounded-lg p-6 animate-pulse">
        <div className="h-5 w-32 bg-muted rounded mb-4" />
        <div className="h-48 bg-muted rounded" />
      </div>
    </div>
  );
}
