export default function Loading() {
  return (
    <div className="min-h-[60vh] flex items-center justify-center px-4">
      <div className="w-full max-w-md space-y-6 animate-pulse">
        <div className="text-center space-y-2">
          <div className="h-8 w-44 bg-muted rounded mx-auto" />
          <div className="h-4 w-56 bg-muted rounded mx-auto" />
        </div>
        <div className="bg-card border border-border rounded-lg p-6 space-y-4">
          <div className="space-y-2">
            <div className="h-4 w-28 bg-muted rounded" />
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
          <div className="space-y-2">
            <div className="h-4 w-36 bg-muted rounded" />
            <div className="h-10 w-full bg-muted rounded-lg" />
          </div>
          <div className="h-11 w-full bg-muted rounded-lg" />
        </div>
      </div>
    </div>
  );
}
