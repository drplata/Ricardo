"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { CheckCircle, XCircle, CircleNotch, EnvelopeSimple } from "@phosphor-icons/react";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { GlassCard } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";

type VerificationState = "loading" | "success" | "error" | "no-token";

function VerifyEmailContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token");

  const [state, setState] = useState<VerificationState>("loading");
  const [message, setMessage] = useState("");
  const [countdown, setCountdown] = useState(5);
  const { t } = useTranslation();

  useEffect(() => {
    if (!token) {
      setState("no-token");
      setMessage("No verification token provided.");
      return;
    }

    // Prevent double-fire in React 18 StrictMode
    const controller = new AbortController();
    let didRun = false;

    const verifyEmail = async () => {
      if (didRun) return;
      didRun = true;
      try {
        const response = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL || "https://api.strategy-investor.com"}/api/v1/auth/verify-email`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
            },
            body: JSON.stringify({ token }),
            signal: controller.signal,
          }
        );

        const data = await response.json();

        if (response.ok) {
          setState("success");
          setMessage(data.message || "Your email has been verified successfully!");
        } else {
          setState("error");
          setMessage(data.detail || "Verification failed. The link may be invalid or expired.");
        }
      } catch (error: unknown) {
        if (error instanceof Error && error.name === "AbortError") return; // component unmounted
        setState("error");
        setMessage("Unable to verify email. Please try again later.");
      }
    };

    verifyEmail();

    return () => {
      controller.abort();
    };
  }, [token]);

  // Countdown and redirect on success
  useEffect(() => {
    if (state === "success" && countdown > 0) {
      const timer = setTimeout(() => setCountdown(countdown - 1), 1000);
      return () => clearTimeout(timer);
    } else if (state === "success" && countdown === 0) {
      router.push("/login");
    }
  }, [state, countdown, router]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-4">
      {/* Theme toggle in corner */}
      <div className="fixed top-[60px] right-4 z-40">
        <ThemeToggle />
      </div>

      <div className="w-full max-w-md">
        {/* Logo */}
        <div className="flex justify-center mb-8">
          <Logo size="lg" />
        </div>

        {/* Card */}
        <GlassCard className="p-8 max-w-md mx-auto text-center" hoverGlow={false}>
          {state === "loading" && (
            <>
              <div className="flex justify-center mb-6">
                <CircleNotch size={64} weight="bold" className="text-primary animate-spin" />
              </div>
              <h1 className="text-2xl font-semibold mb-2">{t("verify_email.verifying_title")}</h1>
              <p className="text-muted-foreground">{t("verify_email.verifying_description")}</p>
            </>
          )}

          {state === "success" && (
            <>
              <div className="flex justify-center mb-6">
                <div className="w-16 h-16 bg-green-500/20 rounded-full flex items-center justify-center">
                  <CheckCircle size={48} weight="fill" className="text-green-500" />
                </div>
              </div>
              <h1 className="text-2xl font-semibold mb-2 text-green-500">{t("verify_email.success_title")}</h1>
              <p className="text-muted-foreground mb-6">{message}</p>
              <p className="text-sm text-muted-foreground mb-4">
                {t("verify_email.redirecting", { seconds: countdown })}
              </p>
              <Link href="/login" className="btn-accent inline-flex items-center gap-2">
                {t("verify_email.sign_in_now")}
              </Link>
            </>
          )}

          {state === "error" && (
            <>
              <div className="flex justify-center mb-6">
                <div className="w-16 h-16 bg-red-500/20 rounded-full flex items-center justify-center">
                  <XCircle size={48} weight="fill" className="text-red-500" />
                </div>
              </div>
              <h1 className="text-2xl font-semibold mb-2 text-red-500">{t("verify_email.error_title")}</h1>
              <p className="text-muted-foreground mb-6">{message}</p>
              <div className="space-y-3">
                <Link href="/register" className="btn-accent w-full inline-block text-center">
                  {t("verify_email.register_again")}
                </Link>
                <Link href="/login" className="btn-outline w-full inline-block text-center">
                  {t("verify_email.back_to_login")}
                </Link>
              </div>
            </>
          )}

          {state === "no-token" && (
            <>
              <div className="flex justify-center mb-6">
                <div className="w-16 h-16 bg-yellow-500/20 rounded-full flex items-center justify-center">
                  <EnvelopeSimple size={48} weight="fill" className="text-yellow-500" />
                </div>
              </div>
              <h1 className="text-2xl font-semibold mb-2">{t("verify_email.no_token_title")}</h1>
              <p className="text-muted-foreground mb-6">
                {t("verify_email.no_token_description")}
              </p>
              <div className="space-y-3">
                <Link href="/login" className="btn-accent w-full inline-block text-center">
                  {t("verify_email.go_to_login")}
                </Link>
              </div>
            </>
          )}
        </GlassCard>

        {/* Footer */}
        <p className="text-center text-sm text-muted-foreground mt-8">
          {t("verify_email.need_help")}{" "}
          <a href="mailto:support@strategy-investor.com" className="text-primary hover:underline">
            {t("verify_email.contact_support")}
          </a>
        </p>
      </div>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-background">
          <CircleNotch size={48} weight="bold" className="text-primary animate-spin" />
        </div>
      }
    >
      <VerifyEmailContent />
    </Suspense>
  );
}
