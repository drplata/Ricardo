"use client";

import { useState } from "react";
import Link from "next/link";
import { Envelope, CircleNotch, CheckCircle, Warning } from "@phosphor-icons/react";
import { authApi } from "@/lib/api";
import { AuthLayout } from "@/components/AuthLayout";
import { GlassCard } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";

export default function ForgotPasswordPage() {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsLoading(true);

    try {
      await authApi.forgotPassword(email);
      setSuccess(true);
    } catch {
      // Always show success to prevent email enumeration
      setSuccess(true);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthLayout backLink={{ label: t("forgot_password.back_to_login"), href: "/login" }}>
      {success ? (
        <GlassCard className="p-8 max-w-md mx-auto text-center" hoverGlow={false}>
          <div className="w-16 h-16 rounded-full bg-green-100 dark:bg-green-900/30 flex items-center justify-center mx-auto mb-6">
            <CheckCircle size={32} weight="fill" className="text-green-600" />
          </div>
          <h1 className="text-2xl font-heading font-bold mb-2">{t("forgot_password.check_email")}</h1>
          <p className="text-muted-foreground mb-6">
            {t("forgot_password.email_sent", { email })}
          </p>
          <p className="text-sm text-muted-foreground mb-6">
            {t("forgot_password.didnt_receive")}{" "}
            <button
              onClick={() => {
                setSuccess(false);
                setEmail("");
              }}
              className="text-primary hover:underline"
            >
              {t("forgot_password.try_again")}
            </button>
          </p>
          <Link href="/login" className="btn-accent w-full block text-center">
            {t("forgot_password.return_to_login")}
          </Link>
        </GlassCard>
      ) : (
        <GlassCard className="p-8 max-w-md mx-auto" hoverGlow={false}>
          <div className="text-center mb-8">
            <div className="w-16 h-16 rounded-full bg-primary/10 flex items-center justify-center mx-auto mb-4">
              <Envelope size={32} weight="duotone" className="text-primary" />
            </div>
            <h1 className="text-2xl font-heading font-bold">{t("forgot_password.title")}</h1>
            <p className="text-muted-foreground mt-2">
              {t("forgot_password.subtitle")}
            </p>
          </div>

          {error && (
            <div className="mb-6 p-4 rounded-lg bg-destructive/10 border border-destructive/30 flex items-center gap-3">
              <Warning size={20} weight="fill" className="text-destructive" />
              <p className="text-sm text-destructive">{error}</p>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label htmlFor="email" className="block text-sm font-medium mb-2">
                {t("forgot_password.email_address")}
              </label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={t("forgot_password.enter_email")}
                required
                className="glass-input w-full"
              />
            </div>

            <button
              type="submit"
              disabled={isLoading || !email}
              className="btn-accent w-full flex items-center justify-center"
            >
              {isLoading ? (
                <CircleNotch size={20} className="animate-spin" />
              ) : (
                t("forgot_password.reset_password")
              )}
            </button>
          </form>
        </GlassCard>
      )}
    </AuthLayout>
  );
}
