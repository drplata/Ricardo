"use client";

import { useRef } from "react";
import Link from "next/link";
import { motion, useInView } from "framer-motion";
import {
  ArrowRight,
  GraduationCap,
  ChatCircleDots,
  PaperPlaneTilt,
} from "@phosphor-icons/react";
import { useTranslation } from "@/lib/i18n";

/* ── Chat bubble component ── */

function ChatBubble({
  role,
  text,
  delay,
  inView,
}: {
  role: "user" | "assistant";
  text: string;
  delay: number;
  inView: boolean;
}) {
  const isUser = role === "user";

  return (
    <motion.div
      className={`flex ${isUser ? "justify-end" : "justify-start"}`}
      initial={{ opacity: 0, y: 12 }}
      animate={inView ? { opacity: 1, y: 0 } : {}}
      transition={{ delay, duration: 0.4, ease: [0.25, 0.1, 0.25, 1] }}
    >
      <div
        className={`max-w-[80%] px-4 py-3 text-sm leading-relaxed ${
          isUser
            ? "bg-[#720886] text-white rounded-2xl rounded-br-md"
            : "bg-white/[0.06] text-white/80 rounded-2xl rounded-bl-md border border-white/[0.06]"
        }`}
      >
        {!isUser && (
          <div className="flex items-center gap-1.5 mb-1.5">
            <GraduationCap size={14} weight="fill" className="text-[#c77ddb]" />
            <span className="text-[11px] font-semibold text-[#c77ddb] uppercase tracking-wide">
              AI Professor
            </span>
          </div>
        )}
        {text}
      </div>
    </motion.div>
  );
}

/* ── Chat preview window ── */

function ChatPreview({ inView }: { inView: boolean }) {
  const conversation = [
    {
      role: "user" as const,
      text: "What's the difference between a growth and a value investing strategy?",
    },
    {
      role: "assistant" as const,
      text: "Great question! Growth investing focuses on companies expected to grow faster than the market — think high P/E ratios and reinvested earnings. Value investing seeks stocks trading below their intrinsic value, often with strong fundamentals but temporary headwinds. Both can work well depending on your risk tolerance and time horizon.",
    },
    {
      role: "user" as const,
      text: "Which one is better for a 10-year horizon?",
    },
    {
      role: "assistant" as const,
      text: "For a 10-year horizon, historically a blend of both tends to outperform. Growth captures innovation cycles while value provides downside protection. I can analyze your risk profile and suggest specific strategies — want me to run that analysis?",
    },
  ];

  return (
    <div className="rounded-2xl border border-white/[0.08] bg-[#0f0f18] overflow-hidden shadow-2xl shadow-black/40">
      {/* Chat header */}
      <div className="px-5 py-3.5 border-b border-white/[0.06] flex items-center gap-3">
        <div className="w-8 h-8 rounded-full bg-[#720886]/30 flex items-center justify-center">
          <GraduationCap size={16} weight="fill" className="text-[#c77ddb]" />
        </div>
        <div>
          <div className="text-sm font-semibold text-white">AI Investment Professor</div>
          <div className="text-[11px] text-white/40">Always available • Personalized guidance</div>
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-[11px] text-emerald-400/80">Online</span>
        </div>
      </div>

      {/* Chat body */}
      <div className="px-5 py-5 space-y-4 max-h-[360px] overflow-hidden">
        {conversation.map((msg, i) => (
          <ChatBubble
            key={i}
            role={msg.role}
            text={msg.text}
            delay={0.3 + i * 0.15}
            inView={inView}
          />
        ))}
      </div>

      {/* Chat input (decorative) */}
      <div className="px-5 py-3.5 border-t border-white/[0.06]">
        <div className="flex items-center gap-3 px-4 py-2.5 rounded-full bg-white/[0.04] border border-white/[0.08]">
          <ChatCircleDots size={18} className="text-white/30" />
          <span className="text-sm text-white/25 flex-1">Ask anything about investing...</span>
          <PaperPlaneTilt size={18} weight="fill" className="text-[#720886]/60" />
        </div>
      </div>
    </div>
  );
}

/* ── AI Professor Section ── */

export function AIProfessorSection() {
  const { t } = useTranslation();
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-100px" });

  return (
    <section ref={ref} className="py-24 relative overflow-hidden">
      {/* Background glow */}
      <div className="absolute top-1/2 left-0 w-[500px] h-[500px] -translate-y-1/2 rounded-full bg-[#720886]/10 blur-[120px] pointer-events-none" />

      <div className="relative container mx-auto px-4">
        <div className="grid lg:grid-cols-2 gap-12 lg:gap-16 items-center">
          {/* Left: Text content */}
          <motion.div
            initial={{ opacity: 0, x: -30 }}
            animate={inView ? { opacity: 1, x: 0 } : {}}
            transition={{ duration: 0.6, ease: [0.25, 0.1, 0.25, 1] }}
          >
            <span className="inline-flex items-center px-3.5 py-1.5 rounded-full border border-[#720886]/30 bg-[#720886]/10 text-[#c77ddb] text-xs font-semibold uppercase tracking-wide">
              <GraduationCap size={14} weight="fill" className="mr-1.5" />
              {t("landing.ai_professor_badge")}
            </span>

            <h2 className="mt-6 text-3xl md:text-4xl font-heading font-bold text-white leading-tight">
              {t("landing.ai_professor_title")}
            </h2>

            <p className="mt-4 text-lg text-white/50 leading-relaxed">
              {t("landing.ai_professor_subtitle")}
            </p>

            {/* Topic list */}
            <ul className="mt-8 space-y-3">
              {[
                t("landing.ai_professor_strategy_q"),
                t("landing.ai_professor_why_q"),
                t("landing.ai_professor_kpi_q"),
                t("landing.ai_professor_start_q"),
              ].map((topic) => (
                <li key={topic} className="flex items-center gap-3 text-white/70">
                  <div className="w-1.5 h-1.5 rounded-full bg-[#c77ddb] flex-shrink-0" />
                  <span className="text-sm">{topic}</span>
                </li>
              ))}
            </ul>

            <div className="mt-10">
              <Link
                href="/learn"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-full
                           bg-[#720886] text-white font-semibold text-sm
                           hover:bg-[#8a0aa3] transition-colors"
              >
                {t("landing.ai_professor_explore")}
                <ArrowRight size={18} weight="bold" />
              </Link>
            </div>
          </motion.div>

          {/* Right: Chat preview */}
          <motion.div
            initial={{ opacity: 0, x: 30 }}
            animate={inView ? { opacity: 1, x: 0 } : {}}
            transition={{ delay: 0.15, duration: 0.6, ease: [0.25, 0.1, 0.25, 1] }}
          >
            <ChatPreview inView={inView} />
          </motion.div>
        </div>
      </div>
    </section>
  );
}
