export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-8">
      {/* Header */}
      <div className="text-center space-y-3 animate-pulse">
        <div className="h-9 w-36 bg-muted rounded mx-auto" />
        <div className="h-4 w-72 bg-muted rounded mx-auto" />
      </div>

      {/* Feature cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {Array.from({ length: 6 }).map((_, i) => (
          <div
            key={i}
            className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse"
          >
            <div className="h-10 w-10 bg-muted rounded-lg" />
            <div className="h-5 w-32 bg-muted rounded" />
            <div className="space-y-2">
              <div className="h-4 w-full bg-muted rounded" />
              <div className="h-4 w-3/4 bg-muted rounded" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
