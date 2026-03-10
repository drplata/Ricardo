"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Eye, EyeSlash, CircleNotch } from "@phosphor-icons/react";
import { authApi, useAuthStore } from "@/lib/api";
import { useTranslation } from "@/lib/i18n";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { PageTransition } from "@/components/ui/PageTransition";
import { GlassCard } from "@/components/ui/GlassCard";
import { passwordSchema } from "@/lib/validation";

// Country options for jurisdiction
const COUNTRIES = [
  { code: "US", name: "United States", jurisdiction: "us" },
  { code: "GB", name: "United Kingdom", jurisdiction: "uk" },
  { code: "CA", name: "Canada", jurisdiction: "ca" },
  { code: "AU", name: "Australia", jurisdiction: "au" },
  { code: "DE", name: "Germany", jurisdiction: "eu" },
  { code: "FR", name: "France", jurisdiction: "eu" },
  { code: "ES", name: "Spain", jurisdiction: "eu" },
  { code: "IT", name: "Italy", jurisdiction: "eu" },
  { code: "NL", name: "Netherlands", jurisdiction: "eu" },
  { code: "CH", name: "Switzerland", jurisdiction: "ch" },
  { code: "SG", name: "Singapore", jurisdiction: "sg" },
  { code: "HK", name: "Hong Kong", jurisdiction: "hk" },
  { code: "JP", name: "Japan", jurisdiction: "jp" },
  { code: "MX", name: "Mexico", jurisdiction: "latam" },
  { code: "BR", name: "Brazil", jurisdiction: "latam" },
];

const registerSchema = z
  .object({
    username: z
      .string()
      .min(3, "Username must be at least 3 characters")
      .max(50, "Username must be at most 50 characters")
      .regex(/^[a-zA-Z0-9_]+$/, "Username can only contain letters, numbers, and underscores"),
    email: z.string().email("Please enter a valid email"),
    password: passwordSchema,
    confirmPassword: z.string(),
    firstName: z.string().optional(),
    lastName: z.string().optional(),
    countryCode: z.string().min(2, "Please select your country"),
    acceptTerms: z.boolean().refine((val) => val === true, {
      message: "You must accept the terms and conditions",
    }),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords don't match",
    path: ["confirmPassword"],
  });

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const router = useRouter();
  const login = useAuthStore((state) => state.login);
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
    watch,
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      countryCode: "",
    },
  });

  const { t } = useTranslation();

  const selectedCountry = watch("countryCode");
  const jurisdiction = COUNTRIES.find(c => c.code === selectedCountry)?.jurisdiction || "us";

  const onSubmit = async (data: RegisterForm) => {
    setIsLoading(true);
    try {
      const response = await authApi.register({
        username: data.username,
        email: data.email,
        password: data.password,
        first_name: data.firstName || undefined,
        last_name: data.lastName || undefined,
        country_code: data.countryCode,
        jurisdiction: jurisdiction,
        accepted_terms: data.acceptTerms,
      });

      // Registration successful - show message about email verification
      toast.success(t("auth.account_created"));
      router.push("/login");
    } catch (error: unknown) {
      const axiosError = error as { response?: { data?: { detail?: string | Array<{ msg: string }> | { message?: string } } } };
      const detail = axiosError.response?.data?.detail;
      let message = "Failed to create account";

      if (typeof detail === "string") {
        message = detail;
      } else if (Array.isArray(detail)) {
        // Pydantic validation errors
        message = detail.map((e: { msg: string }) => e.msg).join(", ");
      } else if (detail?.message) {
        message = detail.message;
      }

      toast.error(message);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <PageTransition className="min-h-screen flex items-center justify-center bg-background p-4">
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
        <GlassCard className="p-8 max-w-md mx-auto" hoverGlow={false}>
          <div className="text-center mb-6">
            <h1 className="text-2xl font-heading font-bold text-foreground">{t("auth.create_account")}</h1>
            <p className="text-muted-foreground mt-1">
              {t("auth.start_free_trial")}
            </p>
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            {/* Name fields row */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="firstName" className="block text-sm font-medium mb-2">
                  {t("auth.first_name")}
                </label>
                <input
                  id="firstName"
                  type="text"
                  className="glass-input"
                  placeholder="John"
                  {...register("firstName")}
                />
              </div>
              <div>
                <label htmlFor="lastName" className="block text-sm font-medium mb-2">
                  {t("auth.last_name")}
                </label>
                <input
                  id="lastName"
                  type="text"
                  className="glass-input"
                  placeholder="Doe"
                  {...register("lastName")}
                />
              </div>
            </div>

            <div>
              <label htmlFor="username" className="block text-sm font-medium mb-2">
                {t("auth.username")}
              </label>
              <input
                id="username"
                type="text"
                className="glass-input"
                placeholder="johndoe123"
                {...register("username")}
              />
              {errors.username && (
                <p className="text-sm text-destructive mt-1">
                  {errors.username.message}
                </p>
              )}
            </div>

            <div>
              <label htmlFor="email" className="block text-sm font-medium mb-2">
                {t("auth.email")}
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                className="glass-input"
                placeholder="you@example.com"
                {...register("email")}
              />
              {errors.email && (
                <p className="text-sm text-destructive mt-1">
                  {errors.email.message}
                </p>
              )}
            </div>

            <div>
              <label htmlFor="countryCode" className="block text-sm font-medium mb-2">
                {t("auth.country")}
              </label>
              <select
                id="countryCode"
                className="glass-input"
                {...register("countryCode")}
              >
                <option value="">{t("auth.select_country")}</option>
                {COUNTRIES.map((country) => (
                  <option key={country.code} value={country.code}>
                    {country.name}
                  </option>
                ))}
              </select>
              {errors.countryCode && (
                <p className="text-sm text-destructive mt-1">
                  {errors.countryCode.message}
                </p>
              )}
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium mb-2">
                {t("auth.password")}
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  className="glass-input pr-10"
                  placeholder="••••••••••••"
                  {...register("password")}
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
              {errors.password && (
                <p className="text-sm text-destructive mt-1">
                  {errors.password.message}
                </p>
              )}
              <p className="text-xs text-muted-foreground mt-1">
                {t("auth.password_requirements")}
              </p>
            </div>

            <div>
              <label htmlFor="confirmPassword" className="block text-sm font-medium mb-2">
                {t("auth.confirm_password")}
              </label>
              <input
                id="confirmPassword"
                type="password"
                autoComplete="new-password"
                className="glass-input"
                placeholder="••••••••••••"
                {...register("confirmPassword")}
              />
              {errors.confirmPassword && (
                <p className="text-sm text-destructive mt-1">
                  {errors.confirmPassword.message}
                </p>
              )}
            </div>

            <div className="flex items-start space-x-2">
              <input
                id="acceptTerms"
                type="checkbox"
                className="mt-1 h-4 w-4 rounded border-border text-primary focus:ring-primary"
                {...register("acceptTerms")}
              />
              <label htmlFor="acceptTerms" className="text-sm text-muted-foreground">
                {t("auth.accept_terms")}{" "}
                <Link href="/terms" className="text-primary hover:underline">
                  {t("auth.terms_of_service")}
                </Link>{" "}
                {t("auth.and")}{" "}
                <Link href="/privacy" className="text-primary hover:underline">
                  {t("auth.privacy_policy")}
                </Link>
              </label>
            </div>
            {errors.acceptTerms && (
              <p className="text-sm text-destructive">
                {errors.acceptTerms.message}
              </p>
            )}

            <button
              type="submit"
              className="btn-accent w-full"
              disabled={isLoading}
            >
              {isLoading ? (
                <>
                  <CircleNotch size={18} weight="bold" className="mr-2 animate-spin" />
                  {t("auth.creating_account")}
                </>
              ) : (
                t("auth.create_account")
              )}
            </button>
          </form>

          <div className="mt-6 text-center text-sm">
            <span className="text-muted-foreground">{t("auth.already_have_account")} </span>
            <Link href="/login" className="text-primary hover:underline font-medium">
              {t("auth.sign_in")}
            </Link>
          </div>
        </GlassCard>
      </div>
    </PageTransition>
  );
}
