"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  GraduationCap,
  BookOpen,
  Sparkle,
  ChartBar,
  Scales,
  Coins,
  ShieldCheck,
  Buildings,
  ChartLineUp,
  CaretDown,
  CaretUp,
} from "@phosphor-icons/react";
import { useAuthStore, contentApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation } from "@/lib/i18n";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";
import type { ContentLearnTopic } from "@/types/api";

/* ── Icon mapping (API returns icon name strings) ── */

const ICON_MAP: Record<string, React.ElementType> = {
  ChartBar,
  Scales,
  ChartLineUp,
  ShieldCheck,
  Buildings,
  Coins,
};

const LEVEL_COLORS: Record<string, string> = {
  beginner: "glass-badge-green",
  intermediate: "glass-badge-purple",
  advanced: "glass-badge-amber",
};

export default function LearnPage() {
  const router = useRouter();
  const { isAuthenticated, _hasHydrated } = useAuthStore();
  const [expandedTopic, setExpandedTopic] = useState<string | null>(null);
  const [expandedArticle, setExpandedArticle] = useState<string | null>(null);
  const [level, setLevel] = useState<string>("all");
  const { t } = useTranslation();

  useEffect(() => {
    if (_hasHydrated && !isAuthenticated) router.push("/login");
  }, [isAuthenticated, _hasHydrated, router]);

  const { data } = useQuery({
    queryKey: ["content-learn"],
    queryFn: () => contentApi.getLearnTopics(),
    staleTime: 60 * 60 * 1000,
  });

  const topics: ContentLearnTopic[] = data?.topics ?? [];
  const filteredTopics = level === "all" ? topics : topics.filter((t) => t.level === level);

  return (
    <AuthenticatedLayout titleKey="learn.title">
        <div className="max-w-4xl mx-auto">
          {/* Header */}
          <PageHeader
            title={t("learn.title")}
            subtitle="Master investing concepts at your own pace"
            actions={
              <div className="p-3 bg-primary/10 rounded-2xl">
                <GraduationCap size={28} weight="fill" className="text-primary" />
              </div>
            }
          />

          {/* AI Professor CTA */}
          <GlassCard hoverGlow={false} className="p-5 mb-6 flex items-center justify-between bg-gradient-to-r from-primary/5 to-amber-500/5">
            <div className="flex items-center gap-3">
              <Sparkle size={24} weight="fill" className="text-amber-500" />
              <div>
                <h3 className="font-semibold text-sm text-foreground">AI Professor</h3>
                <p className="text-xs text-muted-foreground">Ask any investing question and get a personalized explanation</p>
              </div>
            </div>
            <AIProfessorButton concept="investing fundamentals" context="educational" />
          </GlassCard>

          {/* Level Filter */}
          <div className="flex gap-2 mb-6">
            {["all", "beginner", "intermediate", "advanced"].map((l) => (
              <button
                key={l}
                onClick={() => setLevel(l)}
                className={cn(
                  "px-3 py-1.5 rounded-lg text-sm font-medium capitalize transition-colors",
                  level === l ? "bg-primary text-primary-foreground" : "bg-muted/50 hover:bg-muted"
                )}
              >
                {l}
              </button>
            ))}
          </div>

          {/* Topics */}
          <div className="space-y-4 stagger-in">
            {filteredTopics.map((topic) => {
              const Icon = ICON_MAP[topic.icon] ?? ChartBar;
              const isExpanded = expandedTopic === topic.id;
              return (
                <GlassCard key={topic.id} hoverGlow={false} className="overflow-hidden">
                  <button
                    onClick={() => setExpandedTopic(isExpanded ? null : topic.id)}
                    className="w-full p-5 flex items-center gap-4 text-left hover:bg-white/5 transition-colors"
                  >
                    <div className="p-2.5 bg-primary/10 rounded-xl flex-shrink-0">
                      <Icon size={22} weight="fill" className="text-primary" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-0.5">
                        <h3 className="font-heading font-semibold text-foreground">{topic.title}</h3>
                        <span className={cn("text-[10px] px-2 py-0.5 rounded-full font-bold uppercase", LEVEL_COLORS[topic.level])}>
                          {topic.level}
                        </span>
                      </div>
                      <p className="text-sm text-muted-foreground">{topic.description}</p>
                    </div>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <span className="text-xs text-muted-foreground">{topic.articles.length} articles</span>
                      {isExpanded ? <CaretUp size={18} className="text-muted-foreground" /> : <CaretDown size={18} className="text-muted-foreground" />}
                    </div>
                  </button>

                  {isExpanded && (
                    <div className="border-t border-border">
                      {topic.articles.map((article, idx) => {
                        const artKey = `${topic.id}-${idx}`;
                        const isArtExpanded = expandedArticle === artKey;
                        return (
                          <div key={idx} className="border-b border-border last:border-b-0">
                            <button
                              onClick={() => setExpandedArticle(isArtExpanded ? null : artKey)}
                              className="w-full px-5 py-3 flex items-center justify-between text-left hover:bg-white/5 transition-colors"
                            >
                              <div className="flex items-center gap-2">
                                <BookOpen size={16} className="text-muted-foreground" />
                                <span className="font-medium text-sm text-foreground">{article.title}</span>
                              </div>
                              <div className="flex items-center gap-2">
                                <span className="text-xs text-muted-foreground">{article.readTime}</span>
                                {isArtExpanded ? <CaretUp size={14} className="text-muted-foreground" /> : <CaretDown size={14} className="text-muted-foreground" />}
                              </div>
                            </button>
                            {isArtExpanded && (
                              <div className="px-5 pb-5 prose prose-sm dark:prose-invert max-w-none">
                                {article.content.split("\n\n").map((paragraph, pi) => (
                                  <p key={pi} className="text-sm leading-relaxed text-foreground/80 whitespace-pre-line">
                                    {paragraph}
                                  </p>
                                ))}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </GlassCard>
              );
            })}
          </div>
        </div>
    </AuthenticatedLayout>
  );
}
