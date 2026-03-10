export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-56 bg-muted rounded animate-pulse" />

      {/* Filter bar */}
      <div className="flex flex-wrap gap-3 animate-pulse">
        <div className="h-10 w-36 bg-muted rounded-lg" />
        <div className="h-10 w-36 bg-muted rounded-lg" />
        <div className="h-10 w-28 bg-muted rounded-lg" />
      </div>

      {/* 2x2 chart grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
            <div className="h-5 w-36 bg-muted rounded" />
            <div className="h-56 bg-muted rounded" />
          </div>
        ))}
      </div>
    </div>
  );
}
