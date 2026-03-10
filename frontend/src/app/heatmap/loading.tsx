export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header + index selector */}
      <div className="flex items-center justify-between">
        <div className="h-8 w-48 bg-muted rounded animate-pulse" />
        <div className="h-10 w-36 bg-muted rounded-lg animate-pulse" />
      </div>

      {/* Stats bar */}
      <div className="flex gap-4">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="h-6 w-32 bg-muted rounded animate-pulse" />
        ))}
      </div>

      {/* Treemap area */}
      <div className="bg-card border border-border rounded-lg p-4 animate-pulse">
        <div className="h-[500px] bg-muted rounded" />
      </div>

      {/* Sector badges */}
      <div className="flex flex-wrap gap-2">
        {Array.from({ length: 11 }).map((_, i) => (
          <div key={i} className="h-8 w-24 bg-muted rounded-full animate-pulse" />
        ))}
      </div>
    </div>
  );
}
