export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-8">
      {/* Header */}
      <div className="text-center space-y-3 animate-pulse">
        <div className="h-9 w-36 bg-muted rounded mx-auto" />
        <div className="h-4 w-64 bg-muted rounded mx-auto" />
      </div>

      {/* Pricing cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
        {Array.from({ length: 3 }).map((_, i) => (
          <div
            key={i}
            className="bg-card border border-border rounded-lg p-6 space-y-5 animate-pulse"
          >
            <div className="h-5 w-20 bg-muted rounded" />
            <div className="h-9 w-28 bg-muted rounded" />
            <div className="h-4 w-16 bg-muted rounded" />
            <div className="space-y-3 pt-4 border-t border-border">
              {Array.from({ length: 5 }).map((_, j) => (
                <div key={j} className="h-4 w-full bg-muted rounded" />
              ))}
            </div>
            <div className="h-11 w-full bg-muted rounded-lg" />
          </div>
        ))}
      </div>
    </div>
  );
}
