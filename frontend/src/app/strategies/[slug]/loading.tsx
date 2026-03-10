export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 animate-pulse">
        <div className="h-4 w-20 bg-muted rounded" />
        <div className="h-4 w-4 bg-muted rounded" />
        <div className="h-4 w-32 bg-muted rounded" />
      </div>

      {/* Strategy header */}
      <div className="space-y-3 animate-pulse">
        <div className="h-8 w-64 bg-muted rounded" />
        <div className="h-4 w-96 bg-muted rounded" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main content */}
        <div className="lg:col-span-2 space-y-6">
          {/* Performance chart */}
          <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
            <div className="h-5 w-36 bg-muted rounded" />
            <div className="h-64 bg-muted rounded" />
          </div>

          {/* Description */}
          <div className="bg-card border border-border rounded-lg p-6 space-y-3 animate-pulse">
            <div className="h-5 w-28 bg-muted rounded" />
            <div className="space-y-2">
              <div className="h-4 w-full bg-muted rounded" />
              <div className="h-4 w-full bg-muted rounded" />
              <div className="h-4 w-3/4 bg-muted rounded" />
            </div>
          </div>
        </div>

        {/* Sidebar */}
        <div className="space-y-6">
          <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
            <div className="h-5 w-24 bg-muted rounded" />
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="flex justify-between">
                <div className="h-4 w-24 bg-muted rounded" />
                <div className="h-4 w-16 bg-muted rounded" />
              </div>
            ))}
          </div>
          <div className="h-11 w-full bg-muted rounded-lg animate-pulse" />
        </div>
      </div>
    </div>
  );
}
