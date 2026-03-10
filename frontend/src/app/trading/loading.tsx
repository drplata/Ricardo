export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Ticker search */}
      <div className="h-11 w-full max-w-md bg-muted rounded-lg animate-pulse" />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Price chart */}
        <div className="lg:col-span-2 bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
          <div className="flex items-center justify-between">
            <div className="h-6 w-32 bg-muted rounded" />
            <div className="h-4 w-24 bg-muted rounded" />
          </div>
          <div className="h-64 bg-muted rounded" />
        </div>

        {/* Order form panel */}
        <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
          <div className="h-5 w-28 bg-muted rounded" />
          <div className="space-y-3">
            <div className="h-10 w-full bg-muted rounded-lg" />
            <div className="h-10 w-full bg-muted rounded-lg" />
            <div className="h-10 w-full bg-muted rounded-lg" />
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
          <div className="h-11 w-full bg-muted rounded-lg" />
        </div>
      </div>

      {/* Positions table */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-32 bg-muted rounded" />
        <div className="space-y-3">
          <div className="h-10 w-full bg-muted rounded" />
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-12 w-full bg-muted rounded" />
          ))}
        </div>
      </div>
    </div>
  );
}
