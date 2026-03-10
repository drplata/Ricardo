/**
 * Tests for validation.ts — pure-logic password schema & strength utilities.
 */
import { passwordSchema, passwordWithConfirmSchema, getPasswordStrength, getPasswordStrengthLabel } from "../validation";

describe("passwordSchema", () => {
  it("rejects passwords shorter than 12 characters", () => {
    const result = passwordSchema.safeParse("Short1!aB");
    expect(result.success).toBe(false);
  });

  it("rejects passwords without uppercase letters", () => {
    const result = passwordSchema.safeParse("alllowercase1!abc");
    expect(result.success).toBe(false);
  });

  it("rejects passwords without lowercase letters", () => {
    const result = passwordSchema.safeParse("ALLUPPERCASE1!ABC");
    expect(result.success).toBe(false);
  });

  it("rejects passwords without digits", () => {
    const result = passwordSchema.safeParse("NoDigitsHere!abc");
    expect(result.success).toBe(false);
  });

  it("rejects passwords without special characters", () => {
    const result = passwordSchema.safeParse("NoSpecial1abcde");
    expect(result.success).toBe(false);
  });

  it("accepts a valid password meeting all requirements", () => {
    const result = passwordSchema.safeParse("MyStr0ng!Pass");
    expect(result.success).toBe(true);
  });

  it("accepts a long valid password", () => {
    const result = passwordSchema.safeParse("SuperSecure123!@#Password");
    expect(result.success).toBe(true);
  });

  it("rejects empty string", () => {
    const result = passwordSchema.safeParse("");
    expect(result.success).toBe(false);
  });
});

describe("passwordWithConfirmSchema", () => {
  const validPw = "MyStr0ng!Pass";

  it("accepts matching password and confirm", () => {
    const result = passwordWithConfirmSchema.safeParse({
      password: validPw,
      confirmPassword: validPw,
    });
    expect(result.success).toBe(true);
  });

  it("rejects mismatched password and confirm", () => {
    const result = passwordWithConfirmSchema.safeParse({
      password: validPw,
      confirmPassword: "Different1!Pass",
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      const paths = result.error.issues.map((i) => i.path.join("."));
      expect(paths).toContain("confirmPassword");
    }
  });

  it("rejects if password itself is invalid", () => {
    const result = passwordWithConfirmSchema.safeParse({
      password: "short",
      confirmPassword: "short",
    });
    expect(result.success).toBe(false);
  });
});

describe("getPasswordStrength", () => {
  it("returns 0 for empty string", () => {
    expect(getPasswordStrength("")).toBe(0);
  });

  it("returns 1 for short lowercase only", () => {
    // Only lowercase matches → s++
    expect(getPasswordStrength("abc")).toBe(1);
  });

  it("returns 2 for short mixed case", () => {
    expect(getPasswordStrength("aBc")).toBe(2);
  });

  it("returns 4 for 12-char mixed case + digit", () => {
    // >=12: +1, uppercase: +1, lowercase: +1, digit: +1 = 4
    expect(getPasswordStrength("abcdefABCD1x")).toBe(4);
  });

  it("returns 5 for 12-char with all types", () => {
    // >=12: +1, uppercase: +1, lowercase: +1, digit: +1, special: +1 = 5
    expect(getPasswordStrength("abcdefABC1!x")).toBe(5);
  });

  it("returns 6 for 16+ char with all types", () => {
    // >=12: +1, >=16: +1, upper: +1, lower: +1, digit: +1, special: +1 = 6
    expect(getPasswordStrength("abcdefghABCD12!x")).toBe(6);
  });

  it("returns 3 for just length + lowercase + special", () => {
    expect(getPasswordStrength("abcdefghijkl!")).toBe(3);
  });
});

describe("getPasswordStrengthLabel", () => {
  it("returns Weak for score 0", () => {
    expect(getPasswordStrengthLabel(0)).toEqual({ label: "Weak", color: "bg-red-500" });
  });

  it("returns Weak for score 2", () => {
    expect(getPasswordStrengthLabel(2)).toEqual({ label: "Weak", color: "bg-red-500" });
  });

  it("returns Medium for score 3", () => {
    expect(getPasswordStrengthLabel(3)).toEqual({ label: "Medium", color: "bg-yellow-500" });
  });

  it("returns Medium for score 4", () => {
    expect(getPasswordStrengthLabel(4)).toEqual({ label: "Medium", color: "bg-yellow-500" });
  });

  it("returns Strong for score 5", () => {
    expect(getPasswordStrengthLabel(5)).toEqual({ label: "Strong", color: "bg-green-500" });
  });

  it("returns Strong for score 6", () => {
    expect(getPasswordStrengthLabel(6)).toEqual({ label: "Strong", color: "bg-green-500" });
  });
});
