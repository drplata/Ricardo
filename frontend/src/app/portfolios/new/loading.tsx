export default function Loading() {
  return (
    <div className="w-full max-w-3xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-44 bg-muted rounded animate-pulse" />

      {/* Portfolio name input */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-5 animate-pulse">
        <div className="h-5 w-32 bg-muted rounded" />
        <div className="space-y-4">
          <div className="space-y-2">
            <div className="h-4 w-28 bg-muted rounded" />
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
          <div className="space-y-2">
            <div className="h-4 w-36 bg-muted rounded" />
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
        </div>
      </div>

      {/* Stock selection */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-5 animate-pulse">
        <div className="h-5 w-36 bg-muted rounded" />
        <div className="h-11 w-full bg-muted rounded-lg" />
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <div
              key={i}
              className="flex items-center justify-between p-3 bg-muted/50 rounded-lg"
            >
              <div className="h-4 w-20 bg-muted rounded" />
              <div className="h-4 w-16 bg-muted rounded" />
            </div>
          ))}
        </div>
      </div>

      {/* Submit button */}
      <div className="h-11 w-full bg-muted rounded-lg animate-pulse" />
    </div>
  );
}
