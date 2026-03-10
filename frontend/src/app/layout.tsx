import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono, Montserrat } from "next/font/google";
import "./globals.css";
import { Providers } from "@/components/providers";
import { Toaster } from "sonner";
import { BetaBanner } from "@/components/beta-banner";
import { ChunkLoadErrorHandler } from "@/components/ChunkLoadErrorHandler";
import { PWAInstallPrompt } from "@/components/PWAInstallPrompt";
import { PWAUpdateNotification } from "@/components/PWAUpdateNotification";
import { CookieConsent } from "@/components/CookieConsent";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
});

const montserrat = Montserrat({
  subsets: ["latin"],
  variable: "--font-heading",
  weight: ["500", "600", "700"],
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  weight: ["400", "700"], // Only normal + bold — saves ~60 KB vs all weights
});

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 5,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#0a0a0a" },
  ],
};

export const metadata: Metadata = {
  title: "Strategy Investor | AI-Powered Investment Platform",
  description:
    "Intelligent portfolio management with AI-driven insights, options trading, crypto support, and tax optimization.",
  keywords: [
    "investment",
    "portfolio",
    "robo-advisor",
    "AI investing",
    "options trading",
    "cryptocurrency",
    "tax-loss harvesting",
  ],
  authors: [{ name: "Strategy Investor" }],
  openGraph: {
    title: "Strategy Investor",
    description: "AI-Powered Investment Platform",
    url: "https://strategy-investor.com",
    siteName: "Strategy Investor",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "Strategy Investor",
    description: "AI-Powered Investment Platform",
  },
  robots: {
    index: true,
    follow: true,
  },
  manifest: "/manifest.json",
  icons: {
    icon: "/favicon.ico",
    apple: "/apple-touch-icon.png",
  },
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "Strategy Investor",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify({
              "@context": "https://schema.org",
              "@graph": [
                {
                  "@type": "Organization",
                  "@id": "https://strategy-investor.com/#organization",
                  name: "Strategy Investor",
                  url: "https://strategy-investor.com",
                  description:
                    "AI-powered investment platform for portfolio management, options trading, and tax optimization.",
                },
                {
                  "@type": "WebApplication",
                  "@id": "https://strategy-investor.com/#app",
                  name: "Strategy Investor",
                  url: "https://strategy-investor.com",
                  applicationCategory: "FinanceApplication",
                  operatingSystem: "Web",
                  provider: {
                    "@id": "https://strategy-investor.com/#organization",
                  },
                  offers: {
                    "@type": "Offer",
                    price: "0",
                    priceCurrency: "USD",
                  },
                },
              ],
            }),
          }}
        />
      </head>
      <body
        className={`${inter.variable} ${montserrat.variable} ${jetbrainsMono.variable} font-sans antialiased min-h-screen`}
      >
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:absolute focus:top-4 focus:left-4 focus:z-50 focus:px-4 focus:py-2 focus:bg-primary focus:text-primary-foreground focus:rounded-md"
        >
          Skip to main content
        </a>
        <Providers>
          <ChunkLoadErrorHandler />
          <BetaBanner />
          <main id="main-content">
            {children}
          </main>
          <Toaster position="top-right" richColors />
          <PWAInstallPrompt />
          <PWAUpdateNotification />
          <CookieConsent />
        </Providers>
      </body>
    </html>
  );
}
