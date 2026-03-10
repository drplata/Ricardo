import { z } from "zod";

/**
 * Shared password validation — single source of truth for registration,
 * reset-password, and settings/change-password flows.
 *
 * Requirements (matches OWASP recommendations):
 * - Minimum 12 characters
 * - At least one uppercase letter
 * - At least one lowercase letter
 * - At least one digit
 * - At least one special character
 */
export const passwordSchema = z
  .string()
  .min(12, "Password must be at least 12 characters")
  .regex(/[A-Z]/, "Must contain at least one uppercase letter")
  .regex(/[a-z]/, "Must contain at least one lowercase letter")
  .regex(/[0-9]/, "Must contain at least one number")
  .regex(
    /[!@#$%^&*(),.?":{}|<>]/,
    "Must contain at least one special character"
  );

/** Reusable "password + confirm" pair with a match refinement. */
export const passwordWithConfirmSchema = z
  .object({
    password: passwordSchema,
    confirmPassword: z.string(),
  })
  .refine((d) => d.password === d.confirmPassword, {
    message: "Passwords don't match",
    path: ["confirmPassword"],
  });

/** Helper: compute a 0-6 strength score from a plain string. */
export function getPasswordStrength(pw: string): number {
  let s = 0;
  if (pw.length >= 12) s++;
  if (pw.length >= 16) s++;
  if (/[A-Z]/.test(pw)) s++;
  if (/[a-z]/.test(pw)) s++;
  if (/[0-9]/.test(pw)) s++;
  if (/[^A-Za-z0-9]/.test(pw)) s++;
  return s;
}

export function getPasswordStrengthLabel(score: number) {
  if (score <= 2) return { label: "Weak", color: "bg-red-500" } as const;
  if (score <= 4) return { label: "Medium", color: "bg-yellow-500" } as const;
  return { label: "Strong", color: "bg-green-500" } as const;
}
