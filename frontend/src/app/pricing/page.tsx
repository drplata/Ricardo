"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Sparkle, Lightning } from "@phosphor-icons/react";
import { useTranslation } from "@/lib/i18n";
import { PublicLayout } from "@/components/PublicLayout";
import { PricingInteractive } from "@/components/client-islands";
import { contentApi } from "@/lib/api";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";

export default function PricingPage() {
  const { t } = useTranslation();

  const { data } = useQuery({
    queryKey: ["content-pricing-faq"],
    queryFn: () => contentApi.getPricingFaq(),
    staleTime: 60 * 60 * 1000,
  });

  const faqs = data?.faqs ?? [];

  return (
    <PublicLayout>
      {/* Hero */}
      <section className="py-20 md:py-28">
        <div className="container mx-auto px-4 text-center">
          <span className="glass-badge-purple inline-flex items-center mb-6">
            <Sparkle size={16} weight="fill" className="mr-2" />
            {t("pricing_page.badge")}
          </span>
          <h1 className="text-4xl md:text-5xl font-heading font-bold tracking-tight text-foreground mb-6">
            {t("pricing_page.title")}
          </h1>
          <p className="text-xl text-muted-foreground max-w-xl mx-auto mb-10">
            {t("pricing_page.subtitle")}
          </p>

          {/* Client island: billing toggle + cards + comparison table */}
          <PricingInteractive />
        </div>
      </section>

      {/* FAQ -- fetched from content API */}
      <section className="py-20">
        <div className="container mx-auto px-4 max-w-3xl">
          <h2 className="text-2xl font-heading font-bold text-center text-foreground mb-10">
            {t("pricing_page.faq_title")}
          </h2>
          <div className="space-y-6 stagger-in">
            {faqs.map((faq, i) => (
              <GlassCard key={i} hoverGlow={false} className="p-6">
                <h4 className="font-heading font-semibold text-foreground mb-2">{faq.question}</h4>
                <p className="text-muted-foreground text-sm">{faq.answer}</p>
              </GlassCard>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="py-20 gradient-deep-strategy">
        <div className="container mx-auto px-4 text-center">
          <h2 className="text-3xl font-heading font-bold mb-4 text-white">
            {t("pricing_page.cta_title")}
          </h2>
          <p className="text-lg text-white/90 mb-8">
            {t("pricing_page.cta_subtitle")}
          </p>
          <Link
            href="/register"
            className="btn-accent inline-flex items-center justify-center px-8 py-3 rounded-full font-semibold"
          >
            {t("pricing_page.cta_button")}
            <Lightning size={20} weight="fill" className="ml-2" />
          </Link>
        </div>
      </section>
    </PublicLayout>
  );
}
