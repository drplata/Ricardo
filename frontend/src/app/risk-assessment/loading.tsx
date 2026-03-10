export default function Loading() {
  return (
    <div className="w-full max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-48 bg-muted rounded animate-pulse" />
      <div className="h-4 w-72 bg-muted rounded animate-pulse" />

      {/* Questionnaire card */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-6 animate-pulse">
        <div className="h-5 w-60 bg-muted rounded" />
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="space-y-3">
            <div className="h-4 w-64 bg-muted rounded" />
            <div className="flex gap-3">
              {Array.from({ length: 4 }).map((_, j) => (
                <div key={j} className="h-10 w-28 bg-muted rounded-lg" />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
