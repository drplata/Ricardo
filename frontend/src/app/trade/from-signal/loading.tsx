export default function Loading() {
  return (
    <div className="w-full max-w-3xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="h-8 w-44 bg-muted rounded animate-pulse" />

      {/* Signal details card */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-32 bg-muted rounded" />
        <div className="flex items-center gap-4">
          <div className="h-12 w-12 bg-muted rounded" />
          <div className="space-y-2">
            <div className="h-5 w-24 bg-muted rounded" />
            <div className="h-4 w-36 bg-muted rounded" />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div className="space-y-2">
            <div className="h-4 w-16 bg-muted rounded" />
            <div className="h-5 w-20 bg-muted rounded" />
          </div>
          <div className="space-y-2">
            <div className="h-4 w-20 bg-muted rounded" />
            <div className="h-5 w-24 bg-muted rounded" />
          </div>
        </div>
      </div>

      {/* Order form */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4 animate-pulse">
        <div className="h-5 w-28 bg-muted rounded" />
        <div className="space-y-3">
          <div className="h-10 w-full bg-muted rounded-lg" />
          <div className="h-10 w-full bg-muted rounded-lg" />
          <div className="h-10 w-full bg-muted rounded-lg" />
        </div>
        <div className="h-11 w-full bg-muted rounded-lg" />
      </div>
    </div>
  );
}
