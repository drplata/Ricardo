"use client";

import { lazy, Suspense, useRef } from "react";
import Link from "next/link";
import { motion, useInView } from "framer-motion";
import {
  ArrowRight,
  Sparkle,
  Lightning,
  ArrowDown,
} from "@phosphor-icons/react";
import { Logo } from "@/components/ui/Logo";
// ThemeToggle intentionally omitted — landing page is always dark-themed
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { useTranslation } from "@/lib/i18n";

// Code-split heavy sections
const FeaturesGrid = lazy(() =>
  import("@/components/landing/FeaturesGrid").then((m) => ({ default: m.FeaturesGrid }))
);
const AIProfessorSection = lazy(() =>
  import("@/components/landing/AIProfessorSection").then((m) => ({ default: m.AIProfessorSection }))
);
const LandingFooter = lazy(() =>
  import("@/components/landing/LandingFooter").then((m) => ({ default: m.LandingFooter }))
);

/* ── Provider logos (data + AI) ── */

function ProviderLogos() {
  const providers = [
    { name: "FMP", label: "Financial Modeling Prep" },
    { name: "Polygon.io", label: "Polygon.io" },
    { name: "Tiingo", label: "Tiingo" },
    { name: "Google Gemini", label: "Google Gemini" },
    { name: "Anthropic Claude", label: "Anthropic Claude" },
    { name: "xAI Grok", label: "xAI Grok" },
  ];

  return (
    <div className="flex flex-wrap items-center justify-center gap-x-10 gap-y-4">
      {providers.map((p) => (
        <span
          key={p.name}
          className="text-sm font-medium tracking-wide text-white/40
                     hover:text-white/70 transition-colors duration-300 select-none"
          title={p.label}
        >
          {p.name}
        </span>
      ))}
    </div>
  );
}

/* ── Stats counter row ── */

function StatsRow() {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-100px" });

  const stats = [
    { value: "8,000+", label: "Tradable Assets" },
    { value: "87+", label: "Investment Strategies" },
    { value: "15+", label: "Options Strategies" },
    { value: "6", label: "AI & Data Providers" },
  ];

  return (
    <div ref={ref} className="grid grid-cols-2 md:grid-cols-4 gap-8 md:gap-12">
      {stats.map((s, i) => (
        <motion.div
          key={s.label}
          className="text-center"
          initial={{ opacity: 0, y: 24 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ delay: i * 0.1, duration: 0.5, ease: [0.25, 0.1, 0.25, 1] }}
        >
          <div className="text-3xl md:text-4xl font-heading font-bold text-white mb-1">
            {s.value}
          </div>
          <div className="text-sm text-white/50 font-medium">{s.label}</div>
        </motion.div>
      ))}
    </div>
  );
}

/* ── CTA Section ── */

function CtaSection() {
  const { t } = useTranslation();
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-100px" });

  return (
    <section ref={ref} className="relative py-24 overflow-hidden">
      {/* Gradient background */}
      <div className="absolute inset-0 bg-gradient-to-br from-[#720886] via-[#5a0669] to-[#3d044a]" />
      {/* Subtle grid */}
      <div
        className="absolute inset-0 opacity-[0.06]"
        style={{
          backgroundImage: `linear-gradient(rgba(255,255,255,0.3) 1px, transparent 1px),
                            linear-gradient(90deg, rgba(255,255,255,0.3) 1px, transparent 1px)`,
          backgroundSize: "60px 60px",
        }}
      />

      <motion.div
        className="relative container mx-auto px-4 text-center"
        initial={{ opacity: 0, y: 30 }}
        animate={inView ? { opacity: 1, y: 0 } : {}}
        transition={{ duration: 0.6, ease: [0.25, 0.1, 0.25, 1] }}
      >
        <h2 className="text-3xl md:text-5xl font-heading font-bold mb-5 text-white">
          {t("landing.cta_title")}
        </h2>
        <p className="text-lg md:text-xl text-white/80 max-w-2xl mx-auto mb-10">
          {t("landing.cta_subtitle")}
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
          <Link
            href="/register"
            className="inline-flex items-center justify-center px-8 py-3.5 rounded-full
                       bg-white text-[#720886] font-semibold text-base
                       hover:bg-white/90 hover:shadow-lg hover:shadow-white/20
                       transition-all duration-200 active:scale-[0.98]"
          >
            {t("landing.cta_button")}
            <Lightning size={20} weight="fill" className="ml-2" />
          </Link>
          <Link
            href="/pricing"
            className="inline-flex items-center justify-center px-8 py-3.5 rounded-full
                       border-2 border-white/30 text-white font-semibold text-base
                       hover:border-white/60 hover:bg-white/10
                       transition-all duration-200"
          >
            View Pricing
          </Link>
        </div>
      </motion.div>
    </section>
  );
}

/* ── Main Landing Page ── */

export default function HomePage() {
  const { t } = useTranslation();

  return (
    <div className="landing-dark min-h-screen bg-[#0a0a0f] text-white">
      {/* ─── Navigation ─── */}
      <nav className="fixed top-0 left-0 right-0 z-50 backdrop-blur-xl bg-[#0a0a0f]/80 border-b border-white/[0.06]">
        <div className="container mx-auto px-4 h-16 flex items-center justify-between">
          <Logo size="md" />
          <div className="hidden md:flex items-center space-x-8">
            <Link
              href="/features"
              className="text-white/60 hover:text-white transition-colors text-sm font-medium"
            >
              {t("nav.features")}
            </Link>
            <Link
              href="/pricing"
              className="text-white/60 hover:text-white transition-colors text-sm font-medium"
            >
              {t("nav.pricing")}
            </Link>
            <Link
              href="/docs"
              className="text-white/60 hover:text-white transition-colors text-sm font-medium"
            >
              {t("nav.docs")}
            </Link>
          </div>
          <div className="flex items-center space-x-3">
            <LanguageSwitcher compact />
            <Link
              href="/login"
              className="hidden sm:inline-flex text-white/60 hover:text-white transition-colors text-sm font-medium"
            >
              {t("common.sign_in")}
            </Link>
            <Link
              href="/register"
              className="inline-flex items-center justify-center h-9 px-5 rounded-full
                         bg-[#720886] text-white text-sm font-semibold
                         hover:bg-[#8a0aa3] transition-colors"
            >
              {t("landing.start_free_trial")}
            </Link>
          </div>
        </div>
      </nav>

      {/* ─── Hero Section ─── */}
      <section className="relative pt-32 pb-20 md:pt-44 md:pb-32 overflow-hidden">
        {/* Background grid pattern */}
        <div
          className="absolute inset-0 opacity-[0.04]"
          style={{
            backgroundImage: `linear-gradient(rgba(255,255,255,0.5) 1px, transparent 1px),
                              linear-gradient(90deg, rgba(255,255,255,0.5) 1px, transparent 1px)`,
            backgroundSize: "80px 80px",
          }}
        />
        {/* Radial glow */}
        <div className="absolute top-1/4 left-1/2 -translate-x-1/2 w-[800px] h-[600px] rounded-full bg-[#720886]/20 blur-[160px] pointer-events-none" />

        <div className="relative container mx-auto px-4 text-center">
          {/* Badge */}
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.1, duration: 0.5 }}
          >
            <span className="inline-flex items-center px-4 py-1.5 rounded-full border border-[#720886]/40 bg-[#720886]/10 text-[#c77ddb] text-xs font-semibold tracking-wide uppercase">
              <Sparkle size={14} weight="fill" className="mr-1.5" />
              {t("landing.hero_badge")}
            </span>
          </motion.div>

          {/* Title */}
          <motion.h1
            className="mt-8 text-4xl sm:text-5xl md:text-7xl font-heading font-bold tracking-tight leading-[1.1]"
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2, duration: 0.6 }}
          >
            <span className="text-white">{t("landing.hero_title_1")}</span>
            <br />
            <span className="bg-gradient-to-r from-[#c77ddb] via-[#a855f7] to-[#720886] bg-clip-text text-transparent">
              {t("landing.hero_title_2")}
            </span>
          </motion.h1>

          {/* Subtitle */}
          <motion.p
            className="mt-6 text-lg md:text-xl text-white/55 max-w-2xl mx-auto leading-relaxed"
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.35, duration: 0.5 }}
          >
            {t("landing.hero_subtitle")}
          </motion.p>

          {/* CTA Buttons */}
          <motion.div
            className="mt-10 flex flex-col sm:flex-row items-center justify-center gap-4"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.5, duration: 0.5 }}
          >
            <Link
              href="/register"
              className="inline-flex items-center justify-center h-12 px-8 rounded-full
                         bg-[#720886] text-white font-semibold text-base
                         hover:bg-[#8a0aa3] hover:shadow-lg hover:shadow-[#720886]/30
                         transition-all duration-200 active:scale-[0.98]"
            >
              {t("landing.start_free_trial")}
              <ArrowRight size={20} weight="bold" className="ml-2" />
            </Link>
            <Link
              href="/pricing"
              className="inline-flex items-center justify-center h-12 px-8 rounded-full
                         border border-white/20 text-white/80 font-semibold text-base
                         hover:border-white/40 hover:text-white hover:bg-white/5
                         transition-all duration-200"
            >
              View Pricing
            </Link>
          </motion.div>

          <motion.p
            className="mt-5 text-xs text-white/35"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.65, duration: 0.4 }}
          >
            {t("landing.no_credit_card")}
          </motion.p>

          {/* Scroll indicator */}
          <motion.div
            className="mt-16 flex justify-center"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1, duration: 0.5 }}
          >
            <ArrowDown size={20} weight="bold" className="text-white/20 animate-bounce" />
          </motion.div>
        </div>
      </section>

      {/* ─── Social Proof: Provider Logos ─── */}
      <section className="py-12 border-y border-white/[0.06]">
        <div className="container mx-auto px-4">
          <p className="text-center text-xs text-white/30 uppercase tracking-widest font-medium mb-6">
            Powered by leading data &amp; AI providers
          </p>
          <ProviderLogos />
        </div>
      </section>

      {/* ─── Features Grid (code-split) ─── */}
      <Suspense fallback={<div className="py-20" />}>
        <FeaturesGrid />
      </Suspense>

      {/* ─── Stats Section ─── */}
      <section className="py-20 border-t border-white/[0.06]">
        <div className="container mx-auto px-4">
          <StatsRow />
        </div>
      </section>

      {/* ─── AI Professor Section (code-split) ─── */}
      <Suspense fallback={<div className="py-20" />}>
        <AIProfessorSection />
      </Suspense>

      {/* ─── CTA Section ─── */}
      <CtaSection />

      {/* ─── Footer (code-split) ─── */}
      <Suspense fallback={<div className="py-12" />}>
        <LandingFooter />
      </Suspense>
    </div>
  );
}
