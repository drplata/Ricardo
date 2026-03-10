"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CaretRight, House } from "@phosphor-icons/react";
import { useTranslation } from "@/lib/i18n";

/** Map URL segments → i18n keys for translated breadcrumbs */
const SEGMENT_I18N: Record<string, string> = {
  dashboard: "nav.dashboard",
  strategies: "nav.strategies",
  create: "nav.create_strategy",
  community: "nav.community",
  portfolios: "nav.portfolios",
  trading: "nav.trading",
  analysis: "nav.analysis",
  analytics: "nav.advanced_charts",
  advanced: "nav.advanced_charts",
  options: "nav.options",
  crypto: "nav.crypto",
  news: "nav.news",
  tax: "nav.tax",
  billing: "nav.billing",
  watchlist: "nav.watchlist",
  learn: "nav.learn",
  settings: "nav.settings",
  admin: "nav.admin",
  broker: "nav.broker",
  "strategy-explorer": "nav.strategy_explorer",
  reports: "nav.reports",
  alerts: "nav.alerts",
  "data-export": "nav.data_export",
  "api-keys": "nav.api_keys",
};

/**
 * Auto-generating breadcrumb navigation based on the current pathname.
 * Hidden on the root dashboard page. Renders a Home icon → segment chain.
 * All labels are translated via i18n.
 */
export function Breadcrumbs() {
  const pathname = usePathname();
  const { t } = useTranslation();
  if (!pathname || pathname === "/dashboard") return null;

  const segments = pathname.split("/").filter(Boolean);

  const crumbs: { href: string; label: string; isLast: boolean }[] = [];
  for (let i = 0; i < segments.length; i++) {
    const seg = segments[i]!;
    // Skip "analytics" if followed by "advanced" to avoid duplicate label
    if (seg === "analytics" && segments[i + 1] === "advanced") continue;

    const href = "/" + segments.slice(0, i + 1).join("/");
    const i18nKey = SEGMENT_I18N[seg];
    const label = i18nKey
      ? t(i18nKey)
      : seg.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
    const isLast = i === segments.length - 1;
    crumbs.push({ href, label, isLast });
  }

  return (
    <nav
      aria-label="Breadcrumb"
      className="flex items-center gap-1.5 text-sm text-muted-foreground mb-4"
    >
      <Link
        href="/dashboard"
        className="hover:text-foreground transition-colors flex items-center"
      >
        <House size={16} weight="regular" />
      </Link>
      {crumbs.map((crumb) => (
        <span key={crumb.href} className="flex items-center gap-1.5">
          <CaretRight
            size={12}
            weight="bold"
            className="text-muted-foreground/50"
          />
          {crumb.isLast ? (
            <span className="font-medium text-foreground">{crumb.label}</span>
          ) : (
            <Link
              href={crumb.href}
              className="hover:text-foreground transition-colors"
            >
              {crumb.label}
            </Link>
          )}
        </span>
      ))}
    </nav>
  );
}
