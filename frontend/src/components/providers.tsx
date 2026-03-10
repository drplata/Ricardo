"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, useEffect, ReactNode } from "react";
import { ThemeProvider } from "next-themes";
import { ChartModeProvider } from "@/contexts/ChartModeContext";
import { CurrencyProvider } from "@/contexts/CurrencyContext";
import { JurisdictionProvider } from "@/contexts/JurisdictionContext";
import { I18nProvider } from "@/lib/i18n";
import { ScreenReaderAnnouncer } from "@/components/ScreenReaderAnnouncer";
import { initSentry, setSentryUser } from "@/lib/sentry";
import { useAuthStore } from "@/lib/api";

export function Providers({ children }: { children: ReactNode }) {
  // Initialize Sentry on mount
  useEffect(() => {
    initSentry();
  }, []);

  // Keep Sentry user context in sync with auth state
  useEffect(() => {
    return useAuthStore.subscribe((state) => {
      if (state.user) {
        setSentryUser({
          id: state.user.id?.toString(),
          email: state.user.email,
          username: state.user.name || state.user.email,
        });
      } else {
        setSentryUser(null);
      }
    });
  }, []);

  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 60 * 1000, // 1 minute
            gcTime: 10 * 60 * 1000, // Keep unused cache for 10 minutes
            refetchOnWindowFocus: false,
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider
        attribute="class"
        defaultTheme="system"
        enableSystem
        disableTransitionOnChange
      >
        <I18nProvider>
          <CurrencyProvider>
            <JurisdictionProvider>
              <ChartModeProvider>
                <ScreenReaderAnnouncer>
                  {children}
                </ScreenReaderAnnouncer>
              </ChartModeProvider>
            </JurisdictionProvider>
          </CurrencyProvider>
        </I18nProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
