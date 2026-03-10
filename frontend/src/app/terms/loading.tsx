export default function Loading() {
  return (
    <div className="w-full max-w-3xl mx-auto p-6 space-y-6 animate-pulse">
      <div className="h-8 w-48 bg-muted rounded" />
      <div className="space-y-3">
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="h-4 w-full bg-muted rounded" />
        ))}
        <div className="h-4 w-2/3 bg-muted rounded" />
      </div>
    </div>
  );
}
