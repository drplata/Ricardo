"use client";

import Link from "next/link";
import { cn } from "@/lib/utils";

/* ═══════════════════════════════════════════════════════════════════════
   GlassCard — Theme-aware glass-morphic card component

   Works in both light and dark modes using CSS custom properties from
   globals.css. Supports clickable (link) and static modes, with an
   optional aubergine hover-glow effect.
   ═══════════════════════════════════════════════════════════════════════ */

export interface GlassCardProps {
  children: React.ReactNode;
  /** Navigate on click */
  href?: string;
  /** Click handler (non-navigation) */
  onClick?: () => void;
  /** Additional classes */
  className?: string;
  /** Show aubergine glow on hover (default: true) */
  hoverGlow?: boolean;
  /** data-testid for testing */
  "data-testid"?: string;
}

export function GlassCard({
  children,
  href,
  onClick,
  className,
  hoverGlow = true,
  "data-testid": testId,
}: GlassCardProps) {
  const baseClass = cn(
    "block group relative rounded-2xl glass-card",
    "transition-all duration-300",
    hoverGlow && "glass-card-hover",
    (href || onClick) && "cursor-pointer",
    className,
  );

  if (href) {
    return (
      <Link href={href} className={baseClass} data-testid={testId}>
        {children}
        {hoverGlow && <GlowOverlay />}
      </Link>
    );
  }

  if (onClick) {
    return (
      <div
        className={baseClass}
        onClick={onClick}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onClick();
          }
        }}
        role="button"
        tabIndex={0}
        data-testid={testId}
      >
        {children}
        {hoverGlow && <GlowOverlay />}
      </div>
    );
  }

  return (
    <div className={baseClass} data-testid={testId}>
      {children}
      {hoverGlow && <GlowOverlay />}
    </div>
  );
}

function GlowOverlay() {
  return (
    <div
      className="absolute inset-0 rounded-2xl opacity-0 group-hover:opacity-100
                 transition-opacity duration-500 pointer-events-none
                 bg-gradient-to-br from-[#720886]/5 to-transparent"
    />
  );
}

/* ═══════════════════════════════════════════════════════════════════════
   PageHeader — Consistent page header with gradient accent
   ═══════════════════════════════════════════════════════════════════════ */

export interface PageHeaderProps {
  /** Page title */
  title: string;
  /** Subtitle / description */
  subtitle?: string;
  /** Right-side action buttons */
  actions?: React.ReactNode;
  /** Additional classes */
  className?: string;
}

export function PageHeader({
  title,
  subtitle,
  actions,
  className,
}: PageHeaderProps) {
  return (
    <div className={cn("flex items-start justify-between mb-8", className)}>
      <div>
        <h1 className="text-2xl font-heading font-bold text-foreground">
          {title}
        </h1>
        {subtitle && (
          <p className="text-muted-foreground mt-1">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex items-center gap-3">{actions}</div>}
    </div>
  );
}

/* ═══════════════════════════════════════════════════════════════════════
   MetricCard — Stat display with label, value, and optional delta
   ═══════════════════════════════════════════════════════════════════════ */

export interface MetricCardProps {
  /** Small uppercase label */
  label: string;
  /** Large display value */
  value: string | number;
  /** Optional change delta (e.g., "+2.4%") */
  delta?: string;
  /** Is delta positive? Controls color */
  deltaPositive?: boolean;
  /** Icon component (rendered top-right) */
  icon?: React.ReactNode;
  /** Click target */
  href?: string;
  className?: string;
}

export function MetricCard({
  label,
  value,
  delta,
  deltaPositive,
  icon,
  href,
  className,
}: MetricCardProps) {
  return (
    <GlassCard href={href} className={cn("p-5", className)}>
      <div className="flex items-center justify-between mb-3">
        <span className="text-[11px] font-semibold text-muted-foreground uppercase tracking-widest">
          {label}
        </span>
        {icon && (
          <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center">
            {icon}
          </div>
        )}
      </div>
      <div className="text-2xl font-bold text-foreground tabular-nums">
        {value}
      </div>
      {delta && (
        <div
          className={cn(
            "flex items-center gap-1 text-sm mt-1",
            deltaPositive === true && "text-emerald-500 dark:text-emerald-400",
            deltaPositive === false && "text-red-500 dark:text-red-400",
            deltaPositive === undefined && "text-muted-foreground",
          )}
        >
          <span className="tabular-nums">{delta}</span>
        </div>
      )}
    </GlassCard>
  );
}

/* ═══════════════════════════════════════════════════════════════════════
   SectionHeader — In-page section header with optional action
   ═══════════════════════════════════════════════════════════════════════ */

export interface SectionHeaderProps {
  title: string;
  action?: React.ReactNode;
  className?: string;
}

export function SectionHeader({ title, action, className }: SectionHeaderProps) {
  return (
    <div className={cn("flex items-center justify-between mb-4", className)}>
      <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider">
        {title}
      </h2>
      {action}
    </div>
  );
}

export default GlassCard;
