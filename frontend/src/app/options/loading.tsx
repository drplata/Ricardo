export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-8">
      {/* Header */}
      <div className="h-8 w-52 bg-muted rounded animate-pulse" />

      {/* Ticker search card */}
      <div className="bg-card border border-border rounded-lg p-6 animate-pulse">
        <div className="h-10 w-full max-w-md mx-auto bg-muted rounded" />
      </div>

      {/* 2-column grid: pricing calculator + strategy builder */}
      <div className="grid lg:grid-cols-2 gap-8">
        {/* Options Pricing Calculator */}
        <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
          <div className="h-6 w-48 bg-muted rounded" />
          <div className="border-b border-border" />
          <div className="flex gap-2">
            <div className="h-10 w-24 bg-muted rounded" />
            <div className="h-10 w-24 bg-muted rounded" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="space-y-2">
                <div className="h-4 w-20 bg-muted rounded" />
                <div className="h-10 w-full bg-muted rounded" />
              </div>
            ))}
          </div>
          <div className="h-10 w-full bg-muted rounded" />
        </div>

        {/* Strategy Builder */}
        <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
          <div className="h-6 w-40 bg-muted rounded" />
          <div className="border-b border-border" />
          <div className="space-y-3">
            <div className="h-10 w-full bg-muted rounded" />
            <div className="grid grid-cols-2 gap-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="space-y-2">
                  <div className="h-4 w-20 bg-muted rounded" />
                  <div className="h-10 w-full bg-muted rounded" />
                </div>
              ))}
            </div>
            <div className="h-10 w-full bg-muted rounded" />
          </div>
        </div>
      </div>

      {/* Greeks explanation */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-6 w-40 bg-muted rounded" />
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="space-y-2">
              <div className="h-10 w-10 bg-muted rounded-full mx-auto" />
              <div className="h-4 w-16 bg-muted rounded mx-auto" />
              <div className="h-3 w-full bg-muted rounded" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
