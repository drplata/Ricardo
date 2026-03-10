export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-44 bg-muted rounded animate-pulse" />

      {/* Language tabs + search */}
      <div className="flex items-center justify-between">
        <div className="flex gap-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-9 w-16 bg-muted rounded-lg animate-pulse" />
          ))}
        </div>
        <div className="h-10 w-48 bg-muted rounded-lg animate-pulse" />
      </div>

      {/* Translation table */}
      <div className="bg-card border border-border rounded-lg overflow-hidden animate-pulse">
        <div className="h-12 bg-muted/60 border-b border-border" />
        {Array.from({ length: 10 }).map((_, i) => (
          <div key={i} className="flex items-center gap-4 p-4 border-b border-border last:border-0">
            <div className="h-4 w-32 bg-muted rounded" />
            <div className="h-4 w-48 bg-muted rounded flex-1" />
            <div className="h-4 w-48 bg-muted rounded flex-1" />
          </div>
        ))}
      </div>
    </div>
  );
}
