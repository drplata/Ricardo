"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Code,
  Key,
  Lightning,
  BookOpen,
  Terminal,
  ShieldCheck,
  WebhooksLogo,
} from "@phosphor-icons/react";
import { PublicLayout } from "@/components/PublicLayout";
import { contentApi } from "@/lib/api";
import { GlassCard, PageHeader, SectionHeader } from "@/components/ui/GlassCard";

export default function DocsPage() {
  const { data } = useQuery({
    queryKey: ["content-docs"],
    queryFn: () => contentApi.getDocs(),
    staleTime: 60 * 60 * 1000,
  });

  const endpoints = data?.endpoints ?? [];
  const rateLimits = data?.rate_limits ?? [];

  return (
    <PublicLayout>
      <div className="container mx-auto px-4 py-16 max-w-5xl">
        <PageHeader
          title="Documentation"
          subtitle="Everything you need to get started with Strategy Investor — from user guides to API reference."
          className="mb-12"
        />

        {/* Quick Start */}
        <section className="mb-16">
          <SectionHeader title="Quick Start" />
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6 stagger-in">
            <GlassCard href="/register" className="p-6">
              <Lightning size={28} weight="fill" className="text-primary mb-3" />
              <h3 className="font-heading font-semibold text-foreground mb-1 group-hover:text-primary transition-colors">
                Create Account
              </h3>
              <p className="text-sm text-muted-foreground">
                Sign up in 30 seconds and explore the platform with a free plan.
              </p>
            </GlassCard>
            <GlassCard href="/learn" className="p-6">
              <BookOpen size={28} weight="fill" className="text-primary mb-3" />
              <h3 className="font-heading font-semibold text-foreground mb-1 group-hover:text-primary transition-colors">
                Learn Center
              </h3>
              <p className="text-sm text-muted-foreground">
                New to investing? Our AI Professor explains concepts in simple terms.
              </p>
            </GlassCard>
            <GlassCard href="/features" className="p-6">
              <WebhooksLogo size={28} weight="fill" className="text-primary mb-3" />
              <h3 className="font-heading font-semibold text-foreground mb-1 group-hover:text-primary transition-colors">
                Feature Guide
              </h3>
              <p className="text-sm text-muted-foreground">
                Explore all platform features from portfolio management to options trading.
              </p>
            </GlassCard>
          </div>
        </section>

        {/* API Reference */}
        <section className="mb-16">
          <h2 className="text-2xl font-heading font-semibold text-foreground mb-6 flex items-center gap-3">
            <Code size={28} weight="bold" className="text-primary" />
            API Reference
          </h2>
          <GlassCard hoverGlow={false} className="overflow-hidden">
            <div className="p-6 border-b border-border">
              <p className="text-muted-foreground mb-4">
                The Strategy Investor API provides programmatic access to market data, portfolio
                management, strategy analysis, and more. Available on Professional plans.
              </p>
              <div className="flex items-center gap-2 text-sm">
                <span className="glass-badge-green font-mono font-medium">
                  Base URL
                </span>
                <code className="text-sm font-mono text-foreground">https://api.strategy-investor.com</code>
              </div>
            </div>

            <div className="divide-y divide-white/5">
              {endpoints.map((endpoint, i) => (
                <div key={i} className="flex items-start gap-4 p-4 hover:bg-white/5 transition-colors">
                  <span
                    className={`px-2 py-0.5 rounded-md text-xs font-mono font-bold shrink-0 mt-0.5 ${
                      endpoint.method === "GET"
                        ? "glass-badge-purple"
                        : "glass-badge-green"
                    }`}
                  >
                    {endpoint.method}
                  </span>
                  <div>
                    <code className="text-sm font-mono text-foreground">{endpoint.path}</code>
                    <p className="text-xs text-muted-foreground mt-0.5">{endpoint.description}</p>
                  </div>
                </div>
              ))}
            </div>
          </GlassCard>
        </section>

        {/* Authentication */}
        <section className="mb-16">
          <h2 className="text-2xl font-heading font-semibold text-foreground mb-6 flex items-center gap-3">
            <Key size={28} weight="bold" className="text-primary" />
            Authentication
          </h2>
          <GlassCard hoverGlow={false} className="p-6">
            <p className="text-muted-foreground mb-4">
              All API requests require a Bearer token. Obtain one by authenticating with your
              credentials:
            </p>
            <div className="bg-black/20 rounded-2xl p-4 font-mono text-sm overflow-x-auto">
              <pre className="text-foreground">{`curl -X POST https://api.strategy-investor.com/api/v1/auth/login \\
  -H "Content-Type: application/json" \\
  -d '{"email": "your@email.com", "password": "your-password"}'

# Response: { "access_token": "eyJ...", "token_type": "bearer" }

# Use the token in subsequent requests:
curl https://api.strategy-investor.com/api/v1/portfolios \\
  -H "Authorization: Bearer eyJ..."`}</pre>
            </div>
          </GlassCard>
        </section>

        {/* Rate Limits */}
        <section className="mb-16">
          <h2 className="text-2xl font-heading font-semibold text-foreground mb-6 flex items-center gap-3">
            <ShieldCheck size={28} weight="bold" className="text-primary" />
            Rate Limits
          </h2>
          <GlassCard hoverGlow={false} className="p-6 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left py-2 font-medium text-muted-foreground">Plan</th>
                  <th className="text-left py-2 font-medium text-muted-foreground">Rate Limit</th>
                  <th className="text-left py-2 font-medium text-muted-foreground">Burst</th>
                </tr>
              </thead>
              <tbody>
                {rateLimits.map((rl, i) => (
                  <tr key={i} className={i < rateLimits.length - 1 ? "border-b border-border" : ""}>
                    <td className="py-2 text-foreground">{rl.plan}</td>
                    <td className="py-2 text-foreground">{(rl.requests_per_min ?? 0).toLocaleString()} requests/min</td>
                    <td className="py-2 text-foreground">{rl.burst}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-xs text-muted-foreground mt-4">
              Rate limit headers (<code>X-RateLimit-Limit</code>,{" "}
              <code>X-RateLimit-Remaining</code>) are included in all responses.
            </p>
          </GlassCard>
        </section>

        {/* SDK */}
        <section>
          <h2 className="text-2xl font-heading font-semibold text-foreground mb-6 flex items-center gap-3">
            <Terminal size={28} weight="bold" className="text-primary" />
            SDKs &amp; Tools
          </h2>
          <GlassCard hoverGlow={false} className="p-6">
            <p className="text-muted-foreground mb-4">
              Official API clients and tools are coming soon. In the meantime, you can use any HTTP
              client (curl, Postman, httpx) to interact with the REST API.
            </p>
            <p className="text-muted-foreground text-sm">
              Need help?{" "}
              <Link href="/support" className="text-primary hover:underline">
                Contact our support team
              </Link>{" "}
              or email{" "}
              <a href="mailto:api@strategy-investor.com" className="text-primary hover:underline">
                api@strategy-investor.com
              </a>
              .
            </p>
          </GlassCard>
        </section>
      </div>
    </PublicLayout>
  );
}
