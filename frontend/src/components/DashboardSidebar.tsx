"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  ChartBar,
  ChartLine,
  ChartPie,
  Coins,
  CreditCard,
  Export,
  FileText,
  House,
  Key,
  List,
  MagnifyingGlass,
  Receipt,
  SignOut,
  Sparkle,
  Star,
  Target,
  User,
  X,
  ChartLineUp,
  Lightning,
  Newspaper,
  GraduationCap,
  GearSix,
  ShieldStar,
  UsersThree,
  Plugs,
  CaretDown,
  CaretRight,
  ShieldWarning,
  Megaphone,
  CalendarDots,
  ArrowsLeftRight,
  Flask,
  GridFour,
  Robot,
} from "@phosphor-icons/react";
import { useAuthStore, portfolioApi, marketApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useTranslation } from "@/lib/i18n";
import { useJurisdictionOptional } from "@/contexts/JurisdictionContext";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { Logo } from "@/components/ui/Logo";
import { SidebarSearch } from "@/components/CommandPalette";
import type { Icon } from "@phosphor-icons/react";
import type { FeatureFlagName } from "@/types/api";

interface NavItem {
  href: string;
  labelKey: string;
  icon: Icon;
  badge?: string;
  badgeColor?: string;
  /** If set, this nav item is only shown when the feature flag is enabled. */
  featureFlag?: FeatureFlagName;
}

interface NavGroup {
  id: string;
  labelKey: string;
  emoji: string;
  items: NavItem[];
}

// Grouped nav sections — new branded structure
const navGroups: NavGroup[] = [
  {
    id: "pulse",
    labelKey: "nav.group_pulse",
    emoji: "🟢",
    items: [
      { href: "/dashboard", labelKey: "nav.dashboard", icon: House },
      { href: "/watchlist", labelKey: "nav.watchlist", icon: Star },
      { href: "/market-movers", labelKey: "nav.market_movers", icon: Lightning },
      { href: "/heatmap", labelKey: "nav.heatmap", icon: GridFour },
      { href: "/calendars", labelKey: "nav.calendars", icon: CalendarDots },
      { href: "/news", labelKey: "nav.news", icon: Newspaper, badge: "AI", badgeColor: "bg-secondary" },
      { href: "/alerts", labelKey: "nav.alerts", icon: Bell },
    ],
  },
  {
    id: "playbooks",
    labelKey: "nav.group_playbooks",
    emoji: "⭐",
    items: [
      { href: "/strategy-explorer", labelKey: "nav.strategy_explorer", icon: Sparkle, badge: "★" },
      { href: "/strategies", labelKey: "nav.all_strategies", icon: Target },
      { href: "/strategies/community", labelKey: "nav.community", icon: UsersThree },
    ],
  },
  {
    id: "intelligence",
    labelKey: "nav.group_intelligence",
    emoji: "🧠",
    items: [
      { href: "/analysis", labelKey: "nav.ai_analysis", icon: MagnifyingGlass, badge: "AI", badgeColor: "bg-secondary" },
      { href: "/options", labelKey: "nav.options_hub", icon: ChartLineUp, featureFlag: "options_trading" },
      { href: "/crypto", labelKey: "nav.crypto", icon: Coins, featureFlag: "crypto_trading" },
      { href: "/analytics/advanced", labelKey: "nav.advanced_charts", icon: ChartBar },
      { href: "/compare", labelKey: "nav.stock_compare", icon: ArrowsLeftRight },
      { href: "/stress-test", labelKey: "nav.stress_test", icon: ShieldWarning, badge: "New", badgeColor: "bg-secondary" },
      { href: "/robo-advisor", labelKey: "nav.robo_advisor", icon: Robot, badge: "AI", badgeColor: "bg-secondary" },
      { href: "/rl-lab", labelKey: "nav.rl_lab", icon: Flask, badge: "AI", badgeColor: "bg-secondary" },
    ],
  },
  {
    id: "wealth",
    labelKey: "nav.group_wealth",
    emoji: "💰",
    items: [
      { href: "/portfolios", labelKey: "nav.portfolios", icon: ChartPie },
      { href: "/positions", labelKey: "nav.positions", icon: List },
      { href: "/trading", labelKey: "nav.trading", icon: ChartLine, featureFlag: "live_trading" },
      { href: "/reports", labelKey: "nav.performance", icon: FileText },
      { href: "/tax", labelKey: "nav.tax", icon: Receipt, featureFlag: "tax_loss_harvesting" },
    ],
  },
  {
    id: "academy",
    labelKey: "nav.group_academy",
    emoji: "🎓",
    items: [
      { href: "/learn", labelKey: "nav.learn", icon: GraduationCap },
    ],
  },
  {
    id: "community",
    labelKey: "nav.group_community",
    emoji: "📡",
    items: [
      { href: "/signals", labelKey: "nav.signals", icon: Megaphone, badge: "New", badgeColor: "bg-secondary" },
    ],
  },
  {
    id: "system",
    labelKey: "nav.group_system",
    emoji: "⚙️",
    items: [
      { href: "/broker", labelKey: "nav.broker", icon: Plugs },
      { href: "/api-keys", labelKey: "nav.api_keys", icon: Key },
      { href: "/billing", labelKey: "nav.billing", icon: CreditCard },
      { href: "/settings", labelKey: "nav.settings", icon: GearSix },
      { href: "/data-export", labelKey: "nav.data_export", icon: Export },
    ],
  },
];

// Build flat list for route matching
const allNavItems: NavItem[] = navGroups.flatMap((g) => g.items);

interface DashboardSidebarProps {
  mobileOpen?: boolean;
  onMobileClose?: () => void;
  /** Ref to the global search input — focused by Cmd+K */
  searchInputRef?: React.RefObject<HTMLInputElement | null>;
}

export function DashboardSidebar({ mobileOpen = false, onMobileClose, searchInputRef }: DashboardSidebarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuthStore();
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  const jurisdiction = useJurisdictionOptional();
  const isFeatureEnabled = jurisdiction?.isFeatureEnabled ?? (() => true);

  // Determine which groups should be open (auto-expand Pulse + group containing active route)
  const getInitialOpenGroups = useCallback((): Set<string> => {
    const open = new Set<string>(["pulse"]);
    for (const group of navGroups) {
      for (const item of group.items) {
        if (pathname === item.href || pathname?.startsWith(item.href + "/")) {
          open.add(group.id);
          break;
        }
      }
    }
    return open;
  }, [pathname]);

  const [openGroups, setOpenGroups] = useState<Set<string>>(getInitialOpenGroups);

  // Auto-expand group when route changes
  useEffect(() => {
    setOpenGroups((prev) => {
      const next = new Set(prev);
      for (const group of navGroups) {
        for (const item of group.items) {
          if (pathname === item.href || pathname?.startsWith(item.href + "/")) {
            next.add(group.id);
          }
        }
      }
      return next;
    });
  }, [pathname]);

  const toggleGroup = (id: string) => {
    setOpenGroups((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  /** Prefetch TanStack queries on nav-link hover/focus for instant navigation */
  const prefetchRoute = useCallback(
    (href: string) => {
      const opts = { staleTime: 60_000 };
      switch (href) {
        case "/dashboard":
          queryClient.prefetchQuery({ queryKey: ["portfolios"], queryFn: portfolioApi.list, ...opts });
          queryClient.prefetchQuery({ queryKey: ["market-overview"], queryFn: marketApi.marketOverview, ...opts });
          break;
        case "/portfolios":
          queryClient.prefetchQuery({ queryKey: ["portfolios"], queryFn: portfolioApi.list, ...opts });
          break;
        case "/news":
          queryClient.prefetchQuery({ queryKey: ["market-news"], queryFn: () => marketApi.news(20), ...opts });
          break;
      }
    },
    [queryClient]
  );

  const handleLogout = () => {
    logout();
    router.push("/login");
  };

  const isItemActive = (item: NavItem) =>
    pathname === item.href ||
    (item.href !== "/dashboard" &&
      pathname?.startsWith(item.href + "/") &&
      !allNavItems.some(
        (n) =>
          n.href !== item.href &&
          n.href.startsWith(item.href + "/") &&
          (pathname === n.href || pathname?.startsWith(n.href + "/"))
      ));

  const isGroupActive = (group: NavGroup) =>
    group.items.some((item) => isItemActive(item));

  const renderNavLink = (item: NavItem, indent = false) => {
    const active = isItemActive(item);
    const ItemIcon = item.icon;

    return (
      <Link
        key={item.href}
        href={item.href}
        onClick={onMobileClose}
        onMouseEnter={() => prefetchRoute(item.href)}
        onFocus={() => prefetchRoute(item.href)}
        className={cn(
          "nav-item",
          active && "nav-item-active",
          indent && "ml-4 text-[13px]"
        )}
      >
        <ItemIcon
          size={indent ? 16 : 20}
          weight={active ? "fill" : "regular"}
          className={active ? "text-primary-foreground" : ""}
        />
        <span className="truncate">{t(item.labelKey)}</span>
        {item.badge && (
          <span
            className={cn(
              "ml-auto text-xs px-1.5 py-0.5 rounded font-semibold shrink-0",
              item.badgeColor || "bg-primary text-primary-foreground"
            )}
          >
            {item.badge}
          </span>
        )}
      </Link>
    );
  };

  const NavContent = () => (
    <>
      {/* Logo */}
      <div className="p-6 pb-4">
        <Logo size="md" />
      </div>

      {/* Global search */}
      <div className="px-3 pb-3">
        <SidebarSearch inputRef={searchInputRef} onNavigate={onMobileClose} />
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 overflow-y-auto space-y-0.5 scrollbar-thin">
        {/* Grouped sections */}
        {navGroups.map((group) => {
          // Filter out items gated by a disabled feature flag
          const visibleItems = group.items.filter(
            (item) => !item.featureFlag || isFeatureEnabled(item.featureFlag)
          );
          // Hide the entire group if all items are gated away
          if (visibleItems.length === 0) return null;

          const isOpen = openGroups.has(group.id);
          const groupActive = isGroupActive(group);

          return (
            <div key={group.id} className={group.id !== "pulse" ? "pt-2" : ""}>
              <button
                onClick={() => toggleGroup(group.id)}
                className={cn(
                  "w-full flex items-center gap-2 px-3 py-1.5 text-xs font-semibold uppercase tracking-wider rounded-md transition-colors",
                  groupActive
                    ? "text-primary"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
                )}
              >
                {isOpen ? (
                  <CaretDown size={12} weight="bold" />
                ) : (
                  <CaretRight size={12} weight="bold" />
                )}
                <span className="mr-0.5">{group.emoji}</span>
                <span>{t(group.labelKey)}</span>
              </button>

              {isOpen && (
                <div className="mt-0.5 space-y-0.5">
                  {visibleItems.map((item) => renderNavLink(item, true))}
                </div>
              )}
            </div>
          );
        })}

        {/* Admin link — only visible to admins */}
        {user?.is_admin && (
          <div className="pt-2">
            <Link
              href="/admin"
              onClick={onMobileClose}
              className={cn(
                "nav-item",
                pathname?.startsWith("/admin") && "nav-item-active"
              )}
            >
              <ShieldStar
                size={20}
                weight={pathname?.startsWith("/admin") ? "fill" : "regular"}
                className={pathname?.startsWith("/admin") ? "text-primary-foreground" : "text-amber-500"}
              />
              <span>{t("nav.admin")}</span>
            </Link>
          </div>
        )}
      </nav>

      {/* User section (compact) */}
      <div className="p-3 border-t border-border">
        <div className="flex items-center justify-between mb-2">
          <ThemeToggle />
          <LanguageSwitcher compact />
        </div>
        <div className="flex items-center space-x-3 px-3 py-2">
          <div className="w-8 h-8 rounded-full bg-primary/20 flex items-center justify-center shrink-0">
            <User size={16} weight="fill" className="text-primary" />
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-semibold truncate">{user?.display_name || user?.name || user?.email?.split("@")[0] || "User"}</p>
            <p className="text-xs text-muted-foreground truncate capitalize">
              {user?.subscription_tier || "Free"} Plan
            </p>
          </div>
          <button
            onClick={handleLogout}
            className="btn-icon hover:bg-destructive/10 hover:text-destructive"
            aria-label="Log out"
          >
            <SignOut size={18} weight="regular" />
          </button>
        </div>
      </div>
    </>
  );

  return (
    <>
      {/* Desktop Sidebar */}
      <aside className="fixed left-0 top-0 h-full w-64 border-r border-border bg-card hidden lg:flex lg:flex-col z-30">
        <NavContent />
      </aside>

      {/* Mobile Overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 lg:hidden"
          onClick={onMobileClose}
        />
      )}

      {/* Mobile Sidebar */}
      <aside
        className={cn(
          "fixed left-0 top-0 h-full w-64 border-r border-border bg-card z-50 lg:hidden transition-transform duration-300 flex flex-col",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        {/* Close button for mobile */}
        <button
          onClick={onMobileClose}
          className="absolute right-4 top-6 p-2 hover:bg-muted rounded-lg lg:hidden"
          aria-label="Close menu"
        >
          <X size={20} weight="bold" />
        </button>
        <NavContent />
      </aside>
    </>
  );
}

interface MobileHeaderProps {
  title?: string;
  onMenuClick: () => void;
}

export function MobileHeader({ title, onMenuClick }: MobileHeaderProps) {
  return (
    <header className="lg:hidden sticky top-0 z-30 glass-header px-4 py-3">
      <div className="flex items-center justify-between gap-2">
        <button
          onClick={onMenuClick}
          className="btn-icon shrink-0"
          aria-label="Open menu"
        >
          <List size={24} weight="bold" />
        </button>
        {title && (
          <h1 className="text-lg font-heading font-semibold truncate min-w-0 flex-1 text-center">{title}</h1>
        )}
        <div className="shrink-0">
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}

export default DashboardSidebar;
