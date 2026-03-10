export default function Loading() {
  return (
    <div className="w-full max-w-3xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-48 bg-muted rounded animate-pulse" />

      {/* Strategy name & description */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-5 animate-pulse">
        <div className="h-5 w-28 bg-muted rounded" />
        <div className="space-y-4">
          <div className="space-y-2">
            <div className="h-4 w-32 bg-muted rounded" />
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
          <div className="space-y-2">
            <div className="h-4 w-24 bg-muted rounded" />
            <div className="h-24 w-full bg-muted rounded-lg" />
          </div>
        </div>
      </div>

      {/* Factor selection */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-5 animate-pulse">
        <div className="h-5 w-36 bg-muted rounded" />
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-10 bg-muted rounded-lg" />
          ))}
        </div>
      </div>

      {/* Parameters */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-5 animate-pulse">
        <div className="h-5 w-28 bg-muted rounded" />
        <div className="space-y-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="space-y-2">
              <div className="h-4 w-28 bg-muted rounded" />
              <div className="h-10 w-full bg-muted rounded-lg" />
            </div>
          ))}
        </div>
      </div>

      {/* Submit button */}
      <div className="h-11 w-full bg-muted rounded-lg animate-pulse" />
    </div>
  );
}
