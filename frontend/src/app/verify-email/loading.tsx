export default function Loading() {
  return (
    <div className="min-h-[60vh] flex items-center justify-center px-4">
      <div className="w-full max-w-md text-center space-y-6 animate-pulse">
        <div className="h-12 w-12 bg-muted rounded-full mx-auto" />
        <div className="h-8 w-40 bg-muted rounded mx-auto" />
        <div className="h-4 w-64 bg-muted rounded mx-auto" />
        <div className="h-11 w-48 bg-muted rounded-lg mx-auto" />
      </div>
    </div>
  );
}
