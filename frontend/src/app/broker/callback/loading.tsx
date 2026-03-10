export default function Loading() {
  return (
    <div className="w-full max-w-md mx-auto p-6 flex flex-col items-center justify-center min-h-[50vh] space-y-4">
      <div className="h-12 w-12 bg-muted rounded-full animate-pulse" />
      <div className="h-5 w-48 bg-muted rounded animate-pulse" />
      <div className="h-4 w-64 bg-muted rounded animate-pulse" />
    </div>
  );
}
