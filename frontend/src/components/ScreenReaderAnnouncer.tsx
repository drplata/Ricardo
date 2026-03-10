"use client";

import { useEffect, useState, useCallback, createContext, useContext } from "react";

/**
 * Global screen reader live-region announcer.
 *
 * Renders an invisible `aria-live="polite"` region at the root.
 * Call `announce(message)` from anywhere via the `useAnnounce()` hook
 * to push a message that assistive technology will read aloud.
 *
 * Usage:
 *   const announce = useAnnounce();
 *   announce("3 results found");
 */
type AnnounceFunction = (message: string) => void;

const AnnounceContext = createContext<AnnounceFunction>(() => {});

export function useAnnounce(): AnnounceFunction {
  return useContext(AnnounceContext);
}

export function ScreenReaderAnnouncer({ children }: { children: React.ReactNode }) {
  const [message, setMessage] = useState("");

  const announce: AnnounceFunction = useCallback((msg: string) => {
    // Clear first so re-announcing the same message works
    setMessage("");
    requestAnimationFrame(() => setMessage(msg));
  }, []);

  // Auto-clear after 5 seconds to prevent stale announcements
  useEffect(() => {
    if (!message) return;
    const t = setTimeout(() => setMessage(""), 5000);
    return () => clearTimeout(t);
  }, [message]);

  return (
    <AnnounceContext.Provider value={announce}>
      {children}
      <div
        role="status"
        aria-live="polite"
        aria-atomic="true"
        className="sr-only"
      >
        {message}
      </div>
    </AnnounceContext.Provider>
  );
}
