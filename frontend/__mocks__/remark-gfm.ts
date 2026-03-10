// Mock for remark-gfm (ESM-only package incompatible with Jest/CommonJS)
// Returns a no-op plugin — react-markdown mock ignores plugins anyway
export default function remarkGfm() {
  return () => {};
}
