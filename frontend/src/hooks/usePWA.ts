"use client";

import { useCallback, useEffect, useRef, useState } from "react";

interface BeforeInstallPromptEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

interface PWAState {
  /** Whether the app can be installed (install prompt is available) */
  canInstall: boolean;
  /** Whether the app is already running as installed PWA */
  isInstalled: boolean;
  /** Whether a new service worker version is waiting to activate */
  updateAvailable: boolean;
  /** Trigger the native install prompt */
  installApp: () => Promise<boolean>;
  /** Activate the waiting service worker and reload */
  applyUpdate: () => void;
  /** Dismiss the install prompt (hides the banner) */
  dismissInstall: () => void;
}

const DISMISS_KEY = "si-pwa-install-dismissed";
const DISMISS_DAYS = 14; // Don't re-prompt for 14 days after dismissal

export function usePWA(): PWAState {
  const [canInstall, setCanInstall] = useState(false);
  const [isInstalled, setIsInstalled] = useState(false);
  const [updateAvailable, setUpdateAvailable] = useState(false);
  const deferredPromptRef = useRef<BeforeInstallPromptEvent | null>(null);
  const registrationRef = useRef<ServiceWorkerRegistration | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;

    // Check if already installed as PWA
    const isStandalone =
      window.matchMedia("(display-mode: standalone)").matches ||
      (navigator as { standalone?: boolean }).standalone === true;
    setIsInstalled(isStandalone);

    // Check if user recently dismissed the install prompt
    const dismissedAt = localStorage.getItem(DISMISS_KEY);
    const recentlyDismissed =
      dismissedAt &&
      Date.now() - Number(dismissedAt) < DISMISS_DAYS * 24 * 60 * 60 * 1000;

    // Capture the beforeinstallprompt event
    const handleBeforeInstall = (e: Event) => {
      e.preventDefault();
      deferredPromptRef.current = e as BeforeInstallPromptEvent;
      if (!recentlyDismissed && !isStandalone) {
        setCanInstall(true);
      }
    };

    // Detect when app is installed
    const handleInstalled = () => {
      setCanInstall(false);
      setIsInstalled(true);
      deferredPromptRef.current = null;
    };

    window.addEventListener("beforeinstallprompt", handleBeforeInstall);
    window.addEventListener("appinstalled", handleInstalled);

    // Register service worker
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker
        .register("/sw.js", { scope: "/" })
        .then((reg) => {
          registrationRef.current = reg;

          // Check for waiting worker (update ready)
          if (reg.waiting) {
            setUpdateAvailable(true);
          }

          // Listen for new worker installing
          reg.addEventListener("updatefound", () => {
            const newWorker = reg.installing;
            if (!newWorker) return;

            newWorker.addEventListener("statechange", () => {
              if (newWorker.state === "installed" && navigator.serviceWorker.controller) {
                // New version available, current page is controlled by old SW
                setUpdateAvailable(true);
              }
            });
          });
        })
        .catch((err) => {
          console.warn("SW registration failed:", err);
        });

      // Reload when the new SW takes over
      let refreshing = false;
      navigator.serviceWorker.addEventListener("controllerchange", () => {
        if (!refreshing) {
          refreshing = true;
          window.location.reload();
        }
      });
    }

    return () => {
      window.removeEventListener("beforeinstallprompt", handleBeforeInstall);
      window.removeEventListener("appinstalled", handleInstalled);
    };
  }, []);

  const installApp = useCallback(async (): Promise<boolean> => {
    const prompt = deferredPromptRef.current;
    if (!prompt) return false;

    await prompt.prompt();
    const { outcome } = await prompt.userChoice;
    deferredPromptRef.current = null;
    setCanInstall(false);
    return outcome === "accepted";
  }, []);

  const applyUpdate = useCallback(() => {
    const reg = registrationRef.current;
    if (reg?.waiting) {
      reg.waiting.postMessage("skipWaiting");
    }
  }, []);

  const dismissInstall = useCallback(() => {
    localStorage.setItem(DISMISS_KEY, String(Date.now()));
    setCanInstall(false);
  }, []);

  return {
    canInstall,
    isInstalled,
    updateAvailable,
    installApp,
    applyUpdate,
    dismissInstall,
  };
}
