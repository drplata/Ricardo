"use client";

import Link from "next/link";
import Image from "next/image";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

export function LandingFooter() {
  const currentYear = new Date().getFullYear();
  const { resolvedTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const logoSrc = mounted && resolvedTheme === "dark" ? "/logo-purple.png" : "/logo-purple.png";

  return (
    <footer className="border-t border-white/[0.06] bg-[#070710]">
      <div className="container mx-auto px-4 py-14">
        <div className="grid md:grid-cols-5 gap-10 md:gap-8">
          {/* Brand column */}
          <div className="md:col-span-2">
            <Link href="/" className="inline-flex items-center gap-3 mb-4">
              <Image
                src={logoSrc}
                alt="Strategy Investor"
                width={32}
                height={32}
                className="object-contain"
              />
              <span className="text-lg font-heading font-bold text-white">
                Strategy<span className="text-[#c77ddb]">Investor</span>
              </span>
            </Link>
            <p className="text-sm text-white/40 leading-relaxed max-w-xs">
              AI-powered investment platform combining multi-agent analysis, real-time market data,
              and advanced portfolio management.
            </p>
            {/* Provider badges */}
            <div className="mt-5 flex flex-wrap gap-2">
              {["FMP", "Polygon.io", "Tiingo", "Gemini", "Claude", "Grok"].map((p) => (
                <span
                  key={p}
                  className="text-[10px] font-medium px-2 py-0.5 rounded-full
                             border border-white/[0.08] text-white/30"
                >
                  {p}
                </span>
              ))}
            </div>
          </div>

          {/* Product */}
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-widest text-white/50 mb-4">
              Product
            </h4>
            <ul className="space-y-2.5 text-sm">
              <li>
                <Link href="/features" className="text-white/40 hover:text-white/80 transition-colors">
                  Features
                </Link>
              </li>
              <li>
                <Link href="/pricing" className="text-white/40 hover:text-white/80 transition-colors">
                  Pricing
                </Link>
              </li>
              <li>
                <Link href="/docs" className="text-white/40 hover:text-white/80 transition-colors">
                  Documentation
                </Link>
              </li>
              <li>
                <Link href="/learn" className="text-white/40 hover:text-white/80 transition-colors">
                  Learning Center
                </Link>
              </li>
            </ul>
          </div>

          {/* Resources */}
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-widest text-white/50 mb-4">
              Resources
            </h4>
            <ul className="space-y-2.5 text-sm">
              <li>
                <Link href="/learn" className="text-white/40 hover:text-white/80 transition-colors">
                  AI Professor
                </Link>
              </li>
              <li>
                <Link href="/strategies" className="text-white/40 hover:text-white/80 transition-colors">
                  Strategy Explorer
                </Link>
              </li>
              <li>
                <Link href="/support" className="text-white/40 hover:text-white/80 transition-colors">
                  Support
                </Link>
              </li>
            </ul>
          </div>

          {/* Legal */}
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-widest text-white/50 mb-4">
              Legal
            </h4>
            <ul className="space-y-2.5 text-sm">
              <li>
                <Link href="/privacy" className="text-white/40 hover:text-white/80 transition-colors">
                  Privacy Policy
                </Link>
              </li>
              <li>
                <Link href="/terms" className="text-white/40 hover:text-white/80 transition-colors">
                  Terms of Service
                </Link>
              </li>
              <li>
                <Link href="/disclaimer" className="text-white/40 hover:text-white/80 transition-colors">
                  Investment Disclaimer
                </Link>
              </li>
            </ul>
          </div>
        </div>

        {/* Bottom bar */}
        <div className="mt-12 pt-8 border-t border-white/[0.06] flex flex-col md:flex-row items-center justify-between gap-4">
          <p className="text-xs text-white/25">
            © {currentYear} Strategy Investor. All rights reserved.
          </p>
          <p className="text-[11px] text-white/20 max-w-lg text-center md:text-right leading-relaxed">
            Investment information provided is for educational purposes only and does not constitute
            financial advice. Past performance is not indicative of future results.
          </p>
        </div>
      </div>
    </footer>
  );
}
