export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      <div className="h-8 w-56 bg-muted rounded animate-pulse" />
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {Array.from({ length: 2 }).map((_, i) => (
          <div key={i} className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
            <div className="h-5 w-36 bg-muted rounded" />
            <div className="h-4 w-full bg-muted rounded" />
            <div className="h-4 w-3/4 bg-muted rounded" />
            <div className="h-10 w-32 bg-muted rounded" />
          </div>
        ))}
      </div>
    </div>
  );
}
