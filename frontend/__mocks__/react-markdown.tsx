// Mock for react-markdown (ESM-only package incompatible with Jest/CommonJS)
// Renders children as plain text in a div — sufficient for testing UI behavior
import React from "react";

function ReactMarkdown({
  children,
}: {
  children: string;
  remarkPlugins?: unknown[];
  className?: string;
}) {
  return <div data-testid="react-markdown">{children}</div>;
}

export default ReactMarkdown;
