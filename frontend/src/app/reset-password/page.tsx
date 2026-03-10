"use client";

import { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Lock,
  CircleNotch,
  CheckCircle,
  Warning,
  Eye,
  EyeSlash,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import { authApi } from "@/lib/api";
import { AuthLayout } from "@/components/AuthLayout";
import { GlassCard } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { passwordSchema, getPasswordStrength, getPasswordStrengthLabel } from "@/lib/validation";

function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token");

  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [tokenValid, setTokenValid] = useState<boolean | null>(null);
  const { t } = useTranslation();

  // Validate token on mount
  useEffect(() => {
    if (!token) {
      setTokenValid(false);
      return;
    }

    // Optionally verify token with API
    setTokenValid(true);
  }, [token]);

  const validatePassword = () => {
    const result = passwordSchema.safeParse(password);
    if (!result.success) {
      return result.error.issues[0]?.message ?? "Invalid password";
    }
    if (password !== confirmPassword) {
      return t("reset_password.passwords_mismatch");
    }
    return null;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const validationError = validatePassword();
    if (validationError) {
      setError(validationError);
      return;
    }

    setIsLoading(true);

    try {
      await authApi.resetPassword(token!, password);

      setSuccess(true);
    } catch (err: unknown) {
      const axiosError = err as { response?: { data?: { detail?: string } }; message?: string };
      setError(axiosError.response?.data?.detail || axiosError.message || "Something went wrong. Please try again.");
    } finally {
      setIsLoading(false);
    }
  };

  // Password strength indicator — uses shared validation.ts
  const strengthLevel = getPasswordStrength(password);
  const { label: strengthLabel, color: strengthColor } = getPasswordStrengthLabel(strengthLevel);

  if (tokenValid === false) {
    return (
      <GlassCard className="p-8 max-w-md mx-auto text-center" hoverGlow={false}>
        <div className="w-16 h-16 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center mx-auto mb-6">
          <Warning size={32} weight="fill" className="text-red-600" />
        </div>
        <h1 className="text-2xl font-bold mb-2">{t("reset_password.invalid_link")}</h1>
        <p className="text-muted-foreground mb-6">
          {t("reset_password.invalid_link_description")}
        </p>
        <Link href="/forgot-password" className="btn-accent w-full block text-center">
          {t("reset_password.request_new_link")}
        </Link>
      </GlassCard>
    );
  }

  if (success) {
    return (
      <GlassCard className="p-8 max-w-md mx-auto text-center" hoverGlow={false}>
        <div className="w-16 h-16 rounded-full bg-green-100 dark:bg-green-900/30 flex items-center justify-center mx-auto mb-6">
          <CheckCircle size={32} weight="fill" className="text-green-600" />
        </div>
        <h1 className="text-2xl font-bold mb-2">{t("reset_password.success_title")}</h1>
        <p className="text-muted-foreground mb-6">
          {t("reset_password.success_description")}
        </p>
        <Link href="/login" className="btn-accent w-full block text-center">
          {t("reset_password.go_to_login")}
        </Link>
      </GlassCard>
    );
  }

  return (
    <GlassCard className="p-8 max-w-md mx-auto" hoverGlow={false}>
      <div className="text-center mb-8">
        <div className="w-16 h-16 rounded-full bg-primary/10 flex items-center justify-center mx-auto mb-4">
          <Lock size={32} weight="duotone" className="text-primary" />
        </div>
        <h1 className="text-2xl font-bold">{t("reset_password.title")}</h1>
        <p className="text-muted-foreground mt-2">
          {t("reset_password.subtitle")}
        </p>
      </div>

      {error && (
        <div className="mb-6 p-4 rounded-lg bg-destructive/10 border border-destructive/30 flex items-center gap-3">
          <Warning size={20} weight="fill" className="text-destructive flex-shrink-0" />
          <p className="text-sm text-destructive">{error}</p>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        <div>
          <label htmlFor="password" className="block text-sm font-medium mb-2">
            {t("reset_password.new_password")}
          </label>
          <div className="relative">
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter new password"
              required
              className="glass-input w-full pr-10"
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? <EyeSlash size={16} /> : <Eye size={16} />}
            </button>
          </div>

          {/* Password strength indicator */}
          {password && (
            <div className="mt-2">
              <div className="flex gap-1 mb-1">
                {[...Array(6)].map((_, i) => (
                  <div
                    key={i}
                    className={cn(
                      "h-1 flex-1 rounded-full transition-colors",
                      i < strengthLevel ? strengthColor : "bg-muted"
                    )}
                  />
                ))}
              </div>
              <p className="text-xs text-muted-foreground">
                Password strength: <span className="font-medium">{strengthLabel}</span>
              </p>
            </div>
          )}
        </div>

        <div>
          <label htmlFor="confirmPassword" className="block text-sm font-medium mb-2">
            {t("reset_password.confirm_password")}
          </label>
          <div className="relative">
            <input
              id="confirmPassword"
              type={showConfirmPassword ? "text" : "password"}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Confirm new password"
              required
              className={cn(
                "glass-input w-full pr-10",
                confirmPassword && password !== confirmPassword && "border-red-500"
              )}
            />
            <button
              type="button"
              onClick={() => setShowConfirmPassword(!showConfirmPassword)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              aria-label={showConfirmPassword ? "Hide confirm password" : "Show confirm password"}
            >
              {showConfirmPassword ? (
                <EyeSlash size={16} />
              ) : (
                <Eye size={16} />
              )}
            </button>
          </div>
          {confirmPassword && password !== confirmPassword && (
            <p className="text-xs text-red-500 mt-1">{t("reset_password.passwords_mismatch")}</p>
          )}
        </div>

        <div className="text-xs text-muted-foreground">
          {t("reset_password.requirements_title")}
          <ul className="mt-1 space-y-0.5">
            <li className={password.length >= 12 ? "text-green-600" : ""}>
              ✓ {t("reset_password.req_length")}
            </li>
            <li className={/[A-Z]/.test(password) ? "text-green-600" : ""}>
              ✓ {t("reset_password.req_uppercase")}
            </li>
            <li className={/[a-z]/.test(password) ? "text-green-600" : ""}>
              ✓ {t("reset_password.req_lowercase")}
            </li>
            <li className={/[0-9]/.test(password) ? "text-green-600" : ""}>
              ✓ {t("reset_password.req_number")}
            </li>
            <li className={/[!@#$%^&*(),.?":{}|<>]/.test(password) ? "text-green-600" : ""}>
              ✓ {t("reset_password.req_special")}
            </li>
          </ul>
        </div>

        <button
          type="submit"
          disabled={isLoading || !password || !confirmPassword}
          className="btn-accent w-full flex items-center justify-center"
        >
          {isLoading ? <CircleNotch size={20} className="animate-spin" /> : t("reset_password.submit")}
        </button>
      </form>
    </GlassCard>
  );
}

export default function ResetPasswordPage() {
  const { t } = useTranslation();
  return (
    <AuthLayout backLink={{ label: t("reset_password.back_to_login"), href: "/login" }}>
      <Suspense
        fallback={
          <GlassCard className="p-8 max-w-md mx-auto text-center" hoverGlow={false}>
            <CircleNotch size={32} className="animate-spin mx-auto" />
          </GlassCard>
        }
      >
        <ResetPasswordForm />
      </Suspense>
    </AuthLayout>
  );
}
