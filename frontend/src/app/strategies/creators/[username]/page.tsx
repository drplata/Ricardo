import CreatorProfileClient from "./CreatorProfileClient";

// Required for output: 'export' — provide at least one placeholder param.
// Actual creator pages are client-side rendered via useParams().
export async function generateStaticParams() {
  return [{ username: "_" }];
}

export default function Page() {
  return <CreatorProfileClient />;
}
