export default function Loading() {
  return (
    <div className="w-full max-w-3xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="text-center space-y-3 animate-pulse">
        <div className="h-8 w-28 bg-muted rounded mx-auto" />
        <div className="h-4 w-64 bg-muted rounded mx-auto" />
      </div>

      {/* Contact form */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-5 animate-pulse">
        <div className="space-y-4">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="space-y-2">
              <div className="h-4 w-24 bg-muted rounded" />
              <div className="h-10 w-full bg-muted rounded-lg" />
            </div>
          ))}
          <div className="space-y-2">
            <div className="h-4 w-20 bg-muted rounded" />
            <div className="h-28 w-full bg-muted rounded-lg" />
          </div>
        </div>
        <div className="h-11 w-full bg-muted rounded-lg" />
      </div>
    </div>
  );
}
