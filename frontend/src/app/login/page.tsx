"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Eye, EyeSlash, TrendUp, CircleNotch, WarningCircle, ShieldWarning, Lock, XCircle } from "@phosphor-icons/react";
import { authApi, useAuthStore } from "@/lib/api";
import { useTranslation } from "@/lib/i18n";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { PageTransition } from "@/components/ui/PageTransition";
import { GlassCard } from "@/components/ui/GlassCard";

const loginSchema = z.object({
  email: z.string().email("Please enter a valid email"),
  password: z.string().min(1, "Password is required"),
});

type LoginForm = z.infer<typeof loginSchema>;

// Error type classification
type ErrorType = "credentials" | "locked" | "inactive" | "2fa" | "network" | "unknown";

interface LoginError {
  type: ErrorType;
  message: string;
  detail?: string;
}

export default function LoginPage() {
  const router = useRouter();
  const login = useAuthStore((state) => state.login);
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [loginError, setLoginError] = useState<LoginError | null>(null);
  const [requires2FA, setRequires2FA] = useState(false);
  const [totpCode, setTotpCode] = useState("");
  const { t } = useTranslation();

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitted },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    mode: "onSubmit",
    reValidateMode: "onSubmit",
  });

  // Detect browser autofill and sync values into React Hook Form.
  // Browsers fill inputs without firing React onChange, so RHF never sees
  // the value → "Password is required".  We poll briefly after mount and
  // sync the DOM values into RHF so the user can click Sign In normally.
  useEffect(() => {
    let attempts = 0;
    const maxAttempts = 30; // 3 s max
    let synced = false;

    const timer = setInterval(() => {
      attempts++;
      if (attempts > maxAttempts || synced) {
        clearInterval(timer);
        return;
      }

      const emailEl = document.getElementById("email") as HTMLInputElement | null;
      const passEl = document.getElementById("password") as HTMLInputElement | null;
      if (!emailEl || !passEl) return;

      // Detect autofill via webkit pseudo-class
      const isAutofilled =
        (typeof emailEl.matches === "function" && emailEl.matches(":-webkit-autofill")) ||
        (typeof passEl.matches === "function" && passEl.matches(":-webkit-autofill"));

      // Only sync when we have real non-empty values (browsers may hide autofilled passwords)
      const emailVal = emailEl.value;
      const passVal = passEl.value;

      if (isAutofilled || (emailVal.length > 0 && passVal.length > 0)) {
        if (emailVal.length > 0) setValue("email", emailVal, { shouldValidate: false });
        if (passVal.length > 0) setValue("password", passVal, { shouldValidate: false });
        synced = true;
        clearInterval(timer);
      }
    }, 100);

    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setValue]);

  const parseError = (error: unknown): LoginError => {
    const axiosError = error as { response?: { data?: { detail?: string | { message?: string } }; status?: number; headers?: Record<string, string> }; message?: string };
    const detail = axiosError.response?.data?.detail;
    const status = axiosError.response?.status;

    // Network/connection errors
    if (!axiosError.response) {
      return {
        type: "network",
        message: "Unable to connect to server",
        detail: "Please check your internet connection and try again."
      };
    }

    // Parse specific error messages
    if (typeof detail === "string") {
      const lowerDetail = detail.toLowerCase();

      if (lowerDetail.includes("invalid email or password") || lowerDetail.includes("invalid credentials")) {
        return {
          type: "credentials",
          message: "Invalid email or password",
          detail: "Please check your credentials and try again."
        };
      }

      if (lowerDetail.includes("locked") || lowerDetail.includes("too many")) {
        return {
          type: "locked",
          message: "Account temporarily locked",
          detail: detail.includes("minute") ? detail : "Too many failed login attempts. Please try again in 15 minutes."
        };
      }

      if (lowerDetail.includes("inactive") || lowerDetail.includes("disabled") || lowerDetail.includes("suspended")) {
        return {
          type: "inactive",
          message: "Account is inactive",
          detail: "Your account has been deactivated. Please contact support for assistance."
        };
      }

      if (lowerDetail.includes("2fa") || lowerDetail.includes("totp")) {
        return {
          type: "2fa",
          message: "2FA verification required",
          detail: "Please enter your two-factor authentication code."
        };
      }

      if (lowerDetail.includes("not verified") || lowerDetail.includes("verify your email")) {
        return {
          type: "inactive",
          message: "Email not verified",
          detail: "Please verify your email address before logging in. Check your inbox for the verification link."
        };
      }

      return {
        type: "unknown",
        message: detail,
        detail: undefined
      };
    }

    // Handle 403 status code specifically
    if (status === 403) {
      return {
        type: "locked",
        message: "Access denied",
        detail: typeof detail === "object" && detail !== null ? (detail as { message?: string }).message || "Your account access is restricted." : "Your account access is restricted."
      };
    }

    return {
      type: "unknown",
      message: "Login failed",
      detail: "An unexpected error occurred. Please try again."
    };
  };

  const getErrorIcon = (type: ErrorType) => {
    switch (type) {
      case "credentials":
        return <XCircle size={20} weight="fill" />;
      case "locked":
        return <Lock size={20} weight="fill" />;
      case "inactive":
        return <ShieldWarning size={20} weight="fill" />;
      case "2fa":
        return <ShieldWarning size={20} weight="fill" />;
      default:
        return <WarningCircle size={20} weight="fill" />;
    }
  };

  const getErrorColor = (type: ErrorType) => {
    switch (type) {
      case "credentials":
        return "bg-destructive/10 border-destructive/30 text-destructive";
      case "locked":
        return "bg-warning/10 border-warning/30 text-warning";
      case "inactive":
        return "bg-warning/10 border-warning/30 text-warning";
      case "2fa":
        return "bg-primary/10 border-primary/30 text-primary";
      default:
        return "bg-destructive/10 border-destructive/30 text-destructive";
    }
  };

  const onSubmit = async (data: LoginForm) => {
    setIsLoading(true);
    setLoginError(null);

    try {
      const response = await authApi.login(
        data.email,
        data.password,
        requires2FA ? totpCode : undefined
      );
      login(response.access_token, response.refresh_token ?? "", response.user as unknown as Parameters<typeof login>[2]);
      toast.success(t("auth.welcome_back_toast"));
      router.push("/dashboard");
    } catch (error: unknown) {
      const parsedError = parseError(error);
      setLoginError(parsedError);

      // Check if 2FA is required
      const axiosError = error as { response?: { headers?: Record<string, string> } };
      if (axiosError.response?.headers?.["x-2fa-required"] === "true" || parsedError.type === "2fa") {
        setRequires2FA(true);
      }

      // Also show toast for immediate feedback
      toast.error(parsedError.message);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <PageTransition className="min-h-screen flex items-center justify-center bg-background p-4">
      {/* Theme toggle in corner - positioned to not overlap banner */}
      <div className="fixed top-[60px] right-4 z-40">
        <ThemeToggle />
      </div>

      <div className="w-full max-w-md">
        {/* Logo */}
        <div className="flex justify-center mb-8">
          <Logo size="lg" />
        </div>

        {/* Card */}
        <GlassCard className="p-8 max-w-md mx-auto" hoverGlow={false}>
          <div className="text-center mb-6">
            <h1 className="text-2xl font-heading font-bold text-foreground">{t("auth.welcome_back")}</h1>
            <p className="text-muted-foreground mt-1">{t("auth.sign_in_to_account")}</p>
          </div>

          {/* Error Banner */}
          {loginError && (
            <div className={`mb-4 p-4 rounded-lg border ${getErrorColor(loginError.type)}`}>
              <div className="flex items-start gap-3">
                <div className="flex-shrink-0 mt-0.5">
                  {getErrorIcon(loginError.type)}
                </div>
                <div className="flex-1">
                  <p className="font-semibold">{loginError.message}</p>
                  {loginError.detail && (
                    <p className="text-sm mt-1 opacity-90">{loginError.detail}</p>
                  )}
                  {loginError.type === "inactive" && loginError.message.includes("Email not verified") && (
                    <button
                      type="button"
                      className="text-sm mt-2 underline hover:no-underline"
                      onClick={() => router.push("/resend-verification")}
                    >
                      {t("auth.resend_verification")}
                    </button>
                  )}
                  {loginError.type === "locked" && (
                    <p className="text-sm mt-2">
                      <Link href="/forgot-password" className="underline hover:no-underline">
                        Reset your password
                      </Link>
                      {" "}or wait for the lockout to expire.
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setLoginError(null)}
                  className="flex-shrink-0 opacity-70 hover:opacity-100"
                  aria-label="Dismiss error"
                >
                  <XCircle size={16} weight="bold" />
                </button>
              </div>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div>
              <label htmlFor="email" className="block text-sm font-medium mb-2">
                {t("auth.email")}
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                className={`glass-input ${loginError?.type === "credentials" ? "border-red-300" : ""}`}
                placeholder="you@example.com"
                {...register("email")}
                onInput={() => loginError && setLoginError(null)}
              />
              {isSubmitted && errors.email && (
                <p className="text-sm text-destructive mt-1">{errors.email.message}</p>
              )}
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <label htmlFor="password" className="block text-sm font-medium">
                  {t("auth.password")}
                </label>
                <Link
                  href="/forgot-password"
                  className="text-sm text-primary hover:underline"
                >
                  {t("auth.forgot_password")}
                </Link>
              </div>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  className={`glass-input pr-10 ${loginError?.type === "credentials" ? "border-red-300" : ""}`}
                  placeholder="••••••••"
                  {...register("password")}
                  onInput={() => loginError && setLoginError(null)}
                />
                <button
                  type="button"
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground transition-colors"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? (
                    <EyeSlash size={18} weight="regular" />
                  ) : (
                    <Eye size={18} weight="regular" />
                  )}
                </button>
              </div>
              {isSubmitted && errors.password && (
                <p className="text-sm text-destructive mt-1">{errors.password.message}</p>
              )}
            </div>

            {/* 2FA Input - shown when required */}
            {requires2FA && (
              <div>
                <label htmlFor="totp" className="block text-sm font-medium mb-2">
                  {t("auth.two_factor_title")}
                </label>
                <input
                  id="totp"
                  type="text"
                  className="glass-input text-center tracking-widest text-lg"
                  placeholder="------"
                  maxLength={6}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
                  autoFocus
                />
                <p className="text-sm text-muted-foreground mt-1">
                  {t("auth.two_factor_prompt")}
                </p>
              </div>
            )}

            <button
              type="submit"
              className="btn-accent w-full"
              disabled={isLoading || (requires2FA && totpCode.length !== 6)}
            >
              {isLoading ? (
                <>
                  <CircleNotch size={18} weight="bold" className="mr-2 animate-spin" />
                  {t("auth.signing_in")}
                </>
              ) : requires2FA ? (
                t("auth.verify_sign_in")
              ) : (
                t("auth.sign_in")
              )}
            </button>
          </form>

          <div className="mt-6 text-center text-sm">
            <span className="text-muted-foreground">{t("auth.no_account")} </span>
            <Link href="/register" className="text-primary hover:underline font-medium">
              {t("auth.sign_up")}
            </Link>
          </div>
        </GlassCard>
      </div>
    </PageTransition>
  );
}
