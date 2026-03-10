export default function Loading() {
  return (
    <div className="w-full max-w-5xl mx-auto p-6 space-y-6">
      {/* Breadcrumb */}
      <div className="flex gap-2 items-center">
        <div className="h-4 w-20 bg-muted rounded animate-pulse" />
        <div className="h-4 w-4 bg-muted rounded animate-pulse" />
        <div className="h-4 w-32 bg-muted rounded animate-pulse" />
      </div>

      {/* Header */}
      <div className="h-8 w-64 bg-muted rounded animate-pulse" />

      {/* Parameters grid */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-6 animate-pulse">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="space-y-2">
              <div className="h-3 w-28 bg-muted rounded" />
              <div className="h-10 bg-muted rounded-lg" />
            </div>
          ))}
        </div>
        <div className="flex justify-end pt-4">
          <div className="h-10 w-32 bg-muted rounded-lg" />
        </div>
      </div>
    </div>
  );
}
