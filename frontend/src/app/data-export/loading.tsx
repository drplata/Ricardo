export default function Loading() {
  return (
    <div className="w-full max-w-3xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-36 bg-muted rounded animate-pulse" />

      {/* Export options */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-5 animate-pulse">
        <div className="h-5 w-32 bg-muted rounded" />
        <div className="space-y-4">
          <div className="space-y-2">
            <div className="h-4 w-28 bg-muted rounded" />
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
          <div className="space-y-2">
            <div className="h-4 w-24 bg-muted rounded" />
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
          <div className="space-y-2">
            <div className="h-4 w-32 bg-muted rounded" />
            <div className="flex gap-3">
              <div className="h-10 w-32 bg-muted rounded-lg" />
              <div className="h-10 w-32 bg-muted rounded-lg" />
            </div>
          </div>
        </div>
        <div className="h-11 w-full bg-muted rounded-lg" />
      </div>
    </div>
  );
}
