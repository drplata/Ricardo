"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  House,
  Target,
  ChartPie,
  ChartLine,
  DotsThreeCircle,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import type { Icon } from "@phosphor-icons/react";

interface TabItem {
  href: string;
  label: string;
  icon: Icon;
}

const tabs: TabItem[] = [
  { href: "/dashboard", label: "Home", icon: House },
  { href: "/strategies", label: "Strategies", icon: Target },
  { href: "/portfolios", label: "Portfolios", icon: ChartPie },
  { href: "/trading", label: "Trading", icon: ChartLine },
];

interface MobileTabBarProps {
  /** Opens the full sidebar for access to all nav items */
  onMoreClick?: () => void;
}

/**
 * Bottom tab bar for mobile devices.
 * Shows 4 core destinations + a "More" button that opens the sidebar.
 * Hidden on lg+ breakpoints where the sidebar is always visible.
 */
export function MobileTabBar({ onMoreClick }: MobileTabBarProps) {
  const pathname = usePathname();

  return (
    <nav className="fixed bottom-0 left-0 right-0 z-40 lg:hidden border-t border-border bg-card/95 backdrop-blur-sm">
      <div className="flex items-center justify-around h-16 pb-[env(safe-area-inset-bottom,0px)]">
        {tabs.map((tab) => {
          const isActive =
            pathname === tab.href || pathname?.startsWith(tab.href + "/");
          const Icon = tab.icon;
          return (
            <Link
              key={tab.href}
              href={tab.href}
              className={cn(
                "flex flex-col items-center justify-center flex-1 h-full gap-0.5 transition-colors",
                isActive ? "text-primary" : "text-muted-foreground"
              )}
            >
              <Icon size={22} weight={isActive ? "fill" : "regular"} />
              <span className="text-[10px] font-medium">{tab.label}</span>
            </Link>
          );
        })}
        <button
          onClick={onMoreClick}
          className="flex flex-col items-center justify-center flex-1 h-full gap-0.5 text-muted-foreground transition-colors"
        >
          <DotsThreeCircle size={22} weight="regular" />
          <span className="text-[10px] font-medium">More</span>
        </button>
      </div>
    </nav>
  );
}
