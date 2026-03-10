import { useCallback, useRef, useEffect } from "react";

/**
 * Provides a function to make screen reader announcements via an ARIA live region.
 * The live region is automatically created and cleaned up.
 *
 * @param politeness - 'polite' waits for user idle, 'assertive' interrupts immediately
 */
export function useAnnounce(politeness: "polite" | "assertive" = "polite") {
  const regionRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    // Create an off-screen ARIA live region
    const region = document.createElement("div");
    region.setAttribute("role", "status");
    region.setAttribute("aria-live", politeness);
    region.setAttribute("aria-atomic", "true");
    region.style.position = "absolute";
    region.style.width = "1px";
    region.style.height = "1px";
    region.style.overflow = "hidden";
    region.style.clip = "rect(0 0 0 0)";
    region.style.whiteSpace = "nowrap";
    document.body.appendChild(region);
    regionRef.current = region;

    return () => {
      if (region.parentNode) {
        region.parentNode.removeChild(region);
      }
    };
  }, [politeness]);

  const announce = useCallback((message: string) => {
    if (regionRef.current) {
      // Clear first to trigger re-announcement of same message
      regionRef.current.textContent = "";
      // Use requestAnimationFrame to ensure the clear is processed
      requestAnimationFrame(() => {
        if (regionRef.current) {
          regionRef.current.textContent = message;
        }
      });
    }
  }, []);

  return announce;
}
