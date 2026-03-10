export default function Loading() {
  return (
    <div className="w-full max-w-3xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-52 bg-muted rounded animate-pulse" />

      {/* Progress bar */}
      <div className="h-2 w-full bg-muted rounded-full animate-pulse" />

      {/* Step card */}
      <div className="bg-card border border-border rounded-lg p-8 space-y-6 animate-pulse">
        <div className="h-6 w-48 bg-muted rounded" />
        <div className="h-4 w-72 bg-muted rounded" />

        {/* Form fields */}
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="space-y-2">
            <div className="h-3 w-28 bg-muted rounded" />
            <div className="h-11 bg-muted rounded-lg" />
          </div>
        ))}

        {/* Action buttons */}
        <div className="flex justify-between pt-4">
          <div className="h-10 w-24 bg-muted rounded-lg" />
          <div className="h-10 w-24 bg-muted rounded-lg" />
        </div>
      </div>
    </div>
  );
}
