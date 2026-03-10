import CommunityStrategyClient from "./CommunityStrategyClient";

// Required for output: 'export' — provide at least one placeholder param.
// Actual community strategy pages are client-side rendered via useParams().
export async function generateStaticParams() {
  return [{ id: "0" }];
}

export default function Page() {
  return <CommunityStrategyClient />;
}
