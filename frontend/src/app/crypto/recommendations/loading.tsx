export default function Loading() {
  return (
    <div className="w-full max-w-4xl mx-auto p-6 space-y-6">
      <div className="h-8 w-64 bg-muted rounded animate-pulse" />
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="bg-card border border-border rounded-xl p-5 space-y-3 animate-pulse">
            <div className="flex items-center gap-2">
              <div className="h-6 w-6 bg-muted rounded" />
              <div className="h-5 w-24 bg-muted rounded" />
            </div>
            <div className="h-4 w-full bg-muted rounded" />
          </div>
        ))}
      </div>
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-40 bg-muted rounded" />
        <div className="h-12 bg-muted rounded" />
        <div className="flex gap-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-8 w-16 bg-muted rounded-full" />
          ))}
        </div>
      </div>
      <div className="h-12 bg-muted rounded-lg animate-pulse" />
    </div>
  );
}
