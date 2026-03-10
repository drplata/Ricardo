"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Envelope,
  ChatCircleDots,
  BookOpen,
  Question,
  Bug,
  CreditCard,
  ShieldCheck,
  Plugs,
} from "@phosphor-icons/react";
import { PublicLayout } from "@/components/PublicLayout";
import { FAQAccordion } from "@/components/client-islands";
import { useTranslation } from "@/lib/i18n";
import { contentApi } from "@/lib/api";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";
import type { FAQItem } from "@/components/client-islands";

const categories = ["Account", "Billing", "Platform", "Security"];

const categoryIcons: Record<string, React.ReactNode> = {
  Account: <Question size={20} weight="fill" />,
  Billing: <CreditCard size={20} weight="fill" />,
  Platform: <Plugs size={20} weight="fill" />,
  Security: <ShieldCheck size={20} weight="fill" />,
};

export default function SupportPage() {
  const { t } = useTranslation();

  const { data } = useQuery({
    queryKey: ["content-support-faq"],
    queryFn: () => contentApi.getSupportFaq(),
    staleTime: 60 * 60 * 1000,
  });

  const faqs: FAQItem[] = (data?.faqs ?? []).map((f) => ({
    category: f.category ?? "Platform",
    question: f.question,
    answer: f.answer,
  }));

  return (
    <PublicLayout>
      <div className="container mx-auto px-4 py-16 max-w-4xl">
        <PageHeader
          title={t("support_page.title")}
          subtitle={t("support_page.subtitle")}
          className="mb-12"
        />

        {/* Contact Options */}
        <section className="grid sm:grid-cols-3 gap-6 mb-16 stagger-in">
          <GlassCard
            onClick={() => { window.location.href = "mailto:support@strategy-investor.com"; }}
            className="p-6 text-center"
          >
            <Envelope
              size={32}
              weight="fill"
              className="text-primary mx-auto mb-3"
            />
            <h3 className="font-heading font-semibold mb-1 group-hover:text-primary transition-colors">
              {t("support_page.email_support")}
            </h3>
            <p className="text-sm text-muted-foreground">
              support@strategy-investor.com
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              {t("support_page.response_time")}
            </p>
          </GlassCard>
          <GlassCard href="/learn" className="p-6 text-center">
            <BookOpen
              size={32}
              weight="fill"
              className="text-primary mx-auto mb-3"
            />
            <h3 className="font-heading font-semibold mb-1 group-hover:text-primary transition-colors">
              {t("support_page.learn_center")}
            </h3>
            <p className="text-sm text-muted-foreground">
              {t("support_page.learn_description")}
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              {t("support_page.available_247")}
            </p>
          </GlassCard>
          <GlassCard
            onClick={() => { window.location.href = "mailto:bugs@strategy-investor.com"; }}
            className="p-6 text-center"
          >
            <Bug
              size={32}
              weight="fill"
              className="text-primary mx-auto mb-3"
            />
            <h3 className="font-heading font-semibold mb-1 group-hover:text-primary transition-colors">
              {t("support_page.report_bug")}
            </h3>
            <p className="text-sm text-muted-foreground">
              bugs@strategy-investor.com
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              {t("support_page.bug_description")}
            </p>
          </GlassCard>
        </section>

        {/* FAQ — only the accordion items are client islands */}
        <section>
          <h2 className="text-2xl font-heading font-semibold mb-8">
            {t("support_page.faq_title")}
          </h2>

          {categories.map((category) => {
            const categoryFaqs = faqs.filter((f) => f.category === category);
            if (categoryFaqs.length === 0) return null;
            return (
              <div key={category} className="mb-8">
                <div className="flex items-center gap-2 mb-3">
                  <span className="text-primary">{categoryIcons[category]}</span>
                  <h3 className="font-heading font-semibold">{category}</h3>
                </div>
                <GlassCard hoverGlow={false} className="px-6">
                  {categoryFaqs.map((faq, i) => (
                    <FAQAccordion key={i} item={faq} />
                  ))}
                </GlassCard>
              </div>
            );
          })}
        </section>

        {/* Still need help */}
        <section className="mt-16 text-center">
          <GlassCard hoverGlow={false} className="p-8">
            <ChatCircleDots
              size={40}
              weight="fill"
              className="text-primary mx-auto mb-4"
            />
            <h3 className="text-xl font-heading font-semibold mb-2">
              {t("support_page.still_need_help")}
            </h3>
            <p className="text-muted-foreground mb-6 max-w-md mx-auto">
              {t("support_page.still_need_help_description")}
            </p>
            <a
              href="mailto:support@strategy-investor.com"
              className="btn-accent inline-flex"
            >
              <Envelope size={18} weight="bold" className="mr-2" />
              {t("support_page.contact_support")}
            </a>
          </GlassCard>
        </section>
      </div>
    </PublicLayout>
  );
}
