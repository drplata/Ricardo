"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Brain,
  ChartBar,
  ChartLineUp,
  ChartPie,
  Coins,
  GraduationCap,
  Lightning,
  MagnifyingGlass,
  Plugs,
  Receipt,
  Rocket,
  ShieldCheck,
  Sparkle,
  Target,
  TrendUp,
  ArrowRight,
} from "@phosphor-icons/react";
import { PublicLayout } from "@/components/PublicLayout";
import { useTranslation } from "@/lib/i18n";
import { contentApi } from "@/lib/api";
import { GlassCard } from "@/components/ui/GlassCard";
import type { ContentFeature } from "@/types/api";

/* ── Icon mapping (API returns icon ID strings) ── */

const ICON_MAP: Record<string, React.ElementType> = {
  "ai-analysis": Brain,
  "strategy-explorer": Target,
  "portfolio-management": ChartPie,
  "options-trading": ChartLineUp,
  cryptocurrency: Coins,
  "tax-loss-harvesting": Receipt,
  "risk-management": ShieldCheck,
  "advanced-charts": ChartBar,
  "broker-integration": Plugs,
  "ai-professor": GraduationCap,
};

interface FeatureCardProps {
  icon: React.ReactNode;
  title: string;
  description: string;
  highlights: string[];
  badge?: string | null;
}

function FeatureCard({ icon, title, description, highlights, badge }: FeatureCardProps) {
  return (
    <GlassCard className="p-8">
      <div className="flex items-start gap-4 mb-4">
        <div className="w-14 h-14 rounded-2xl bg-accent flex items-center justify-center shrink-0">
          {icon}
        </div>
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-xl font-heading font-semibold text-foreground">{title}</h3>
            {badge && (
              <span className="glass-badge-purple text-xs font-semibold">
                {badge}
              </span>
            )}
          </div>
          <p className="text-muted-foreground mt-1">{description}</p>
        </div>
      </div>
      <ul className="space-y-2 ml-[4.5rem]">
        {highlights.map((item, i) => (
          <li key={i} className="flex items-start gap-2 text-sm text-muted-foreground">
            <span className="text-primary mt-0.5">{"\u2713"}</span>
            {item}
          </li>
        ))}
      </ul>
    </GlassCard>
  );
}

function renderFeatureCard(feature: ContentFeature) {
  const Icon = ICON_MAP[feature.id] ?? Sparkle;
  return (
    <FeatureCard
      key={feature.id}
      icon={<Icon size={28} weight="fill" className="text-primary" />}
      title={feature.title}
      description={feature.description}
      badge={feature.badge}
      highlights={feature.highlights}
    />
  );
}

export default function FeaturesPage() {
  const { t } = useTranslation();

  const { data } = useQuery({
    queryKey: ["content-features"],
    queryFn: () => contentApi.getFeatures(),
    staleTime: 60 * 60 * 1000,
  });

  const features = data?.features ?? [];

  return (
    <PublicLayout>
      {/* Hero */}
      <section className="py-20 md:py-28">
        <div className="container mx-auto px-4 text-center">
          <span className="glass-badge-purple inline-flex items-center mb-6">
            <Sparkle size={16} weight="fill" className="mr-2" />
            {t("features_page.badge")}
          </span>
          <h1 className="text-4xl md:text-5xl font-heading font-bold tracking-tight text-foreground mb-6">
            {t("features_page.title_1")}
            <br />
            <span className="gradient-text-aubergine">{t("features_page.title_2")}</span>
          </h1>
          <p className="text-xl text-muted-foreground max-w-2xl mx-auto mb-10">
            {t("features_page.subtitle")}
          </p>
        </div>
      </section>

      {/* Core Features */}
      <section className="pb-20">
        <div className="container mx-auto px-4">
          <div className="grid lg:grid-cols-2 gap-8 stagger-in">
            {features.map(renderFeatureCard)}
          </div>
        </div>
      </section>

      {/* Additional Features */}
      <section className="py-20 bg-muted/30">
        <div className="container mx-auto px-4">
          <div className="text-center mb-12">
            <h2 className="text-3xl font-heading font-bold text-foreground mb-4">{t("features_page.extra_title")}</h2>
            <p className="text-muted-foreground max-w-xl mx-auto">
              {t("features_page.extra_subtitle")}
            </p>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6 max-w-5xl mx-auto stagger-in">
            {[
              { icon: <MagnifyingGlass size={22} weight="fill" />, label: "Thousands of Tradable Assets" },
              { icon: <Lightning size={22} weight="fill" />, label: "Real-Time Market Data" },
              { icon: <TrendUp size={22} weight="fill" />, label: "Market News & Signals" },
              { icon: <Rocket size={22} weight="fill" />, label: "Watchlists & Alerts" },
            ].map((item, i) => (
              <GlassCard
                key={i}
                hoverGlow={false}
                className="flex items-center gap-3 p-4 rounded-2xl"
              >
                <div className="text-primary">{item.icon}</div>
                <span className="font-medium text-sm text-foreground">{item.label}</span>
              </GlassCard>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="py-20 gradient-deep-strategy">
        <div className="container mx-auto px-4 text-center">
          <h2 className="text-3xl md:text-4xl font-heading font-bold mb-4 text-white">
            {t("features_page.cta_title")}
          </h2>
          <p className="text-xl text-white/90 max-w-xl mx-auto mb-10">
            {t("features_page.cta_subtitle")}
          </p>
          <Link
            href="/register"
            className="btn-accent inline-flex items-center justify-center px-8 py-3 rounded-full font-semibold"
          >
            {t("features_page.cta_button")}
            <ArrowRight size={20} weight="bold" className="ml-2" />
          </Link>
        </div>
      </section>
    </PublicLayout>
  );
}
