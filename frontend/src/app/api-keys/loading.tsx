export default function Loading() {
  return (
    <div className="w-full max-w-3xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-32 bg-muted rounded animate-pulse" />

      {/* API key cards */}
      <div className="space-y-4">
        {Array.from({ length: 3 }).map((_, i) => (
          <div
            key={i}
            className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse"
          >
            <div className="flex items-center justify-between">
              <div className="h-5 w-32 bg-muted rounded" />
              <div className="h-8 w-20 bg-muted rounded-lg" />
            </div>
            <div className="h-10 w-full bg-muted rounded-lg" />
            <div className="flex items-center gap-4">
              <div className="h-4 w-28 bg-muted rounded" />
              <div className="h-4 w-24 bg-muted rounded" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
