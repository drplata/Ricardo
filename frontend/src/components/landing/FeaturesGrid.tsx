"use client";

import { useRef } from "react";
import { motion, useInView } from "framer-motion";
import {
  Brain,
  ChartBar,
  ChartLineUp,
  CurrencyBtc,
  Receipt,
  ShieldCheck,
} from "@phosphor-icons/react";
import { useTranslation } from "@/lib/i18n";

/* ── Static feature data (no API call needed — landing copy is fixed) ── */

interface FeatureItem {
  id: string;
  icon: React.ElementType;
  titleKey: string;
  descKey: string;
}

const FEATURES: FeatureItem[] = [
  {
    id: "ai-analysis",
    icon: Brain,
    titleKey: "landing.feature_ai_title",
    descKey: "landing.feature_ai_desc",
  },
  {
    id: "portfolio-management",
    icon: ChartBar,
    titleKey: "landing.feature_portfolio_title",
    descKey: "landing.feature_portfolio_desc",
  },
  {
    id: "options-trading",
    icon: ChartLineUp,
    titleKey: "landing.feature_options_title",
    descKey: "landing.feature_options_desc",
  },
  {
    id: "crypto-support",
    icon: CurrencyBtc,
    titleKey: "landing.feature_crypto_title",
    descKey: "landing.feature_crypto_desc",
  },
  {
    id: "tax-loss-harvesting",
    icon: Receipt,
    titleKey: "landing.feature_tax_title",
    descKey: "landing.feature_tax_desc",
  },
  {
    id: "risk-management",
    icon: ShieldCheck,
    titleKey: "landing.feature_risk_title",
    descKey: "landing.feature_risk_desc",
  },
];

/* ── Single Feature Card ── */

function FeatureCard({ feature, index }: { feature: FeatureItem; index: number }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const Icon = feature.icon;

  return (
    <motion.div
      ref={ref}
      className="group relative p-6 rounded-2xl border border-white/[0.06]
                 bg-white/[0.02] backdrop-blur-sm
                 hover:border-[#720886]/40 hover:bg-white/[0.04]
                 transition-all duration-300"
      initial={{ opacity: 0, y: 30 }}
      animate={inView ? { opacity: 1, y: 0 } : {}}
      transition={{
        delay: index * 0.08,
        duration: 0.5,
        ease: [0.25, 0.1, 0.25, 1],
      }}
    >
      {/* Glow on hover */}
      <div
        className="absolute -inset-px rounded-2xl opacity-0 group-hover:opacity-100 transition-opacity duration-500 pointer-events-none"
        style={{
          background: "radial-gradient(400px circle at var(--mouse-x, 50%) var(--mouse-y, 50%), rgba(114,8,134,0.12), transparent 60%)",
        }}
      />

      <div className="relative">
        <div className="w-11 h-11 rounded-xl bg-[#720886]/15 flex items-center justify-center mb-4
                        group-hover:bg-[#720886]/25 transition-colors duration-300">
          <Icon size={22} weight="fill" className="text-[#c77ddb]" />
        </div>
        <h3 className="text-lg font-heading font-semibold text-white mb-2">
          {t(feature.titleKey)}
        </h3>
        <p className="text-sm text-white/50 leading-relaxed">
          {t(feature.descKey)}
        </p>
      </div>
    </motion.div>
  );
}

/* ── Features Grid Section ── */

export function FeaturesGrid() {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-80px" });

  return (
    <section className="py-24 relative">
      {/* Subtle gradient */}
      <div className="absolute inset-0 bg-gradient-to-b from-transparent via-[#720886]/[0.03] to-transparent pointer-events-none" />

      <div ref={ref} className="relative container mx-auto px-4">
        {/* Section header */}
        <motion.div
          className="text-center mb-16"
          initial={{ opacity: 0, y: 20 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ duration: 0.5 }}
        >
          <span className="text-xs font-semibold uppercase tracking-widest text-[#c77ddb]">
            {t("landing.features_kicker")}
          </span>
          <h2 className="mt-3 text-3xl md:text-4xl font-heading font-bold text-white">
            {t("landing.features_title")}
          </h2>
          <p className="mt-4 text-lg text-white/50 max-w-2xl mx-auto">
            {t("landing.features_subtitle")}
          </p>
        </motion.div>

        {/* Cards grid */}
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          {FEATURES.map((feature, i) => (
            <FeatureCard key={feature.id} feature={feature} index={i} />
          ))}
        </div>
      </div>
    </section>
  );
}
