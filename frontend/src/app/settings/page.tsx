"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  User,
  Globe,
  Bell,
  Palette,
  Lock,
  Eye,
  EyeSlash,
  CheckCircle,
  Moon,
  Sun,
  CurrencyDollar,
  Translate,
  ShieldCheck,
} from "@phosphor-icons/react";
import { api, useAuthStore, userApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation, useI18n as useI18nFull } from "@/lib/i18n";
import { useCurrency as useCurrencyCtx } from "@/contexts/CurrencyContext";
import { AuthGuard } from "@/components/AuthGuard";
import { toast } from "sonner";
import { useTheme } from "next-themes";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { PageHeader, GlassCard } from "@/components/ui/GlassCard";

type Tab = "profile" | "regional" | "notifications" | "appearance" | "security";

export default function SettingsPage() {
  return (
    <AuthGuard>
      <SettingsContent />
    </AuthGuard>
  );
}

function SettingsContent() {
  const [activeTab, setActiveTab] = useState<Tab>("profile");
  const { t } = useTranslation();

  const tabs: { id: Tab; label: string; icon: React.ElementType }[] = [
    { id: "profile", label: "Profile", icon: User },
    { id: "regional", label: "Regional", icon: Globe },
    { id: "notifications", label: "Notifications", icon: Bell },
    { id: "appearance", label: "Appearance", icon: Palette },
    { id: "security", label: "Security", icon: Lock },
  ];

  return (
    <AuthenticatedLayout titleKey="settings.title">
        <div className="max-w-3xl mx-auto">
          {/* Header */}
          <PageHeader
            title={t("settings.title")}
            subtitle="Manage your account and preferences"
            actions={<AIProfessorButton concept="Account Settings" context="Managing your account preferences, regional settings, notification preferences, and security options" />}
          />

          {/* Tab Bar */}
          <div className="flex flex-wrap gap-1 p-1 glass-card rounded-2xl mb-6" role="tablist" aria-label="Settings">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const isSelected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  role="tab"
                  aria-selected={isSelected}
                  aria-controls={`panel-${tab.id}`}
                  id={`tab-${tab.id}`}
                  onClick={() => setActiveTab(tab.id)}
                  className={cn(
                    "flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-colors",
                    isSelected
                      ? "bg-primary text-primary-foreground shadow-sm"
                      : "hover:bg-white/10"
                  )}
                >
                  <Icon size={16} weight={isSelected ? "fill" : "regular"} />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* Content */}
          <div role="tabpanel" id={`panel-${activeTab}`} aria-labelledby={`tab-${activeTab}`}>
            {activeTab === "profile" && <ProfileTab />}
            {activeTab === "regional" && <RegionalTab />}
            {activeTab === "notifications" && <NotificationsTab />}
            {activeTab === "appearance" && <AppearanceTab />}
            {activeTab === "security" && <SecurityTab />}
          </div>
        </div>
    </AuthenticatedLayout>
  );
}

/* ── Profile Tab ── */
function ProfileTab() {
  const { user, setUser } = useAuthStore();
  const [displayName, setDisplayName] = useState(user?.display_name || user?.name || "");
  const [bio, setBio] = useState(user?.bio || "");

  const saveMut = useMutation({
    mutationFn: async () => {
      const resp = await api.patch("/users/me", { display_name: displayName, bio });
      return resp.data;
    },
    onSuccess: (data) => {
      if (data.user) setUser(data.user);
      toast.success("Profile updated");
    },
    onError: () => toast.error("Failed to update profile"),
  });

  return (
    <div className="space-y-6 stagger-in">
      <GlassCard className="p-6 space-y-4" hoverGlow={false}>
        <h3 className="font-heading font-semibold">Profile Information</h3>
        <div>
          <label className="text-sm font-medium block mb-1">Username</label>
          <input className="glass-input w-full opacity-60" value={user?.username || user?.name || ""} disabled />
          <p className="text-xs text-muted-foreground mt-1">Username cannot be changed</p>
        </div>
        <div>
          <label className="text-sm font-medium block mb-1">Email</label>
          <input className="glass-input w-full opacity-60" value={user?.email || ""} disabled />
        </div>
        <div>
          <label className="text-sm font-medium block mb-1">Display Name</label>
          <input className="glass-input w-full" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
        </div>
        <div>
          <label className="text-sm font-medium block mb-1">Bio</label>
          <textarea className="glass-input w-full" rows={3} value={bio} onChange={(e) => setBio(e.target.value)} placeholder="Tell us about yourself..." />
        </div>
        <button onClick={() => saveMut.mutate()} className="btn-accent text-sm" disabled={saveMut.isPending}>
          {saveMut.isPending ? "Saving..." : "Save Changes"}
        </button>
      </GlassCard>

      {/* Account Info */}
      <GlassCard className="p-6" hoverGlow={false}>
        <h3 className="font-heading font-semibold mb-3">Account Details</h3>
        <div className="grid grid-cols-2 gap-4 text-sm">
          <div><span className="text-muted-foreground">Role:</span> <span className="font-medium capitalize">{user?.role || "user"}</span></div>
          <div><span className="text-muted-foreground">Tier:</span> <span className="font-medium capitalize">{user?.subscription_tier || "free"}</span></div>
          <div><span className="text-muted-foreground">Credits:</span> <span className="font-medium">{user?.ai_credits ?? "—"}</span></div>
          <div><span className="text-muted-foreground">Joined:</span> <span className="font-medium">{user?.created_at ? new Date(user.created_at).toLocaleDateString() : "—"}</span></div>
        </div>
      </GlassCard>
    </div>
  );
}

/* ── Regional Tab ── */
function RegionalTab() {
  const { currency: ctxCurrency, setCurrency: setCtxCurrency } = useCurrencyCtx();
  const { locale: i18nLocale, setLocale: setI18nLocale } = useI18nFull();

  const [currency, setCurrencyLocal] = useState(ctxCurrency);
  const [language, setLanguage] = useState(i18nLocale);
  const [jurisdiction, setJurisdiction] = useState(() => {
    if (typeof window !== "undefined") return localStorage.getItem("preferred-jurisdiction") || "us";
    return "us";
  });
  const [saving, setSaving] = useState(false);

  const jurisdictionToCountry: Record<string, string> = {
    us: "US", uk: "GB", eu: "DE", mx: "MX", ca: "CA", au: "AU", ch: "CH", sg: "SG", hk: "HK", other: "US",
  };

  const save = async () => {
    setSaving(true);
    try {
      // Update currency via context (persists to localStorage + triggers rate fetch)
      setCtxCurrency(currency as import("@/contexts/CurrencyContext").CurrencyCode);

      // Update language via i18n context
      setI18nLocale(language as import("@/lib/i18n").Locale);

      localStorage.setItem("preferred-jurisdiction", jurisdiction);

      // Persist jurisdiction to the backend
      await userApi.updateJurisdiction({
        jurisdiction,
        country_code: jurisdictionToCountry[jurisdiction] || "US",
      });

      toast.success("Regional preferences saved");
    } catch {
      // localStorage still saved even if backend fails
      toast.success("Preferences saved locally");
    } finally {
      setSaving(false);
    }
  };

  return (
    <GlassCard className="p-6 space-y-5" hoverGlow={false}>
      <h3 className="font-heading font-semibold">Regional Preferences</h3>

      <div>
        <label className="text-sm font-medium flex items-center gap-2 mb-1">
          <Translate size={16} /> Language
        </label>
        <select className="glass-input w-full" value={language} onChange={(e) => setLanguage(e.target.value as typeof language)}>
          <option value="en">English</option>
          <option value="es">Español</option>
          <option value="fr">Français</option>
          <option value="de">Deutsch</option>
          <option value="pt">Português</option>
        </select>
      </div>

      <div>
        <label className="text-sm font-medium flex items-center gap-2 mb-1">
          <CurrencyDollar size={16} /> Display Currency
        </label>
        <select className="glass-input w-full" value={currency} onChange={(e) => setCurrencyLocal(e.target.value as typeof currency)}>
          <option value="USD">USD — US Dollar ($)</option>
          <option value="EUR">EUR — Euro (€)</option>
          <option value="GBP">GBP — British Pound (£)</option>
          <option value="JPY">JPY — Japanese Yen (¥)</option>
          <option value="MXN">MXN — Mexican Peso (MX$)</option>
          <option value="CAD">CAD — Canadian Dollar (C$)</option>
          <option value="AUD">AUD — Australian Dollar (A$)</option>
          <option value="CHF">CHF — Swiss Franc</option>
          <option value="SGD">SGD — Singapore Dollar (S$)</option>
          <option value="HKD">HKD — Hong Kong Dollar (HK$)</option>
          <option value="INR">INR — Indian Rupee (₹)</option>
          <option value="BRL">BRL — Brazilian Real (R$)</option>
          <option value="CNY">CNY — Chinese Yuan (¥)</option>
          <option value="KRW">KRW — South Korean Won (₩)</option>
        </select>
      </div>

      <div>
        <label className="text-sm font-medium flex items-center gap-2 mb-1">
          <Globe size={16} /> Tax Jurisdiction
        </label>
        <select className="glass-input w-full" value={jurisdiction} onChange={(e) => setJurisdiction(e.target.value)}>
          <option value="us">United States</option>
          <option value="uk">United Kingdom</option>
          <option value="eu">European Union</option>
          <option value="mx">Mexico</option>
          <option value="ca">Canada</option>
          <option value="au">Australia</option>
          <option value="ch">Switzerland</option>
          <option value="sg">Singapore</option>
          <option value="hk">Hong Kong</option>
          <option value="other">Other</option>
        </select>
        <p className="text-xs text-muted-foreground mt-1">Used for tax estimates and regulatory disclaimers</p>
      </div>

      <button onClick={save} disabled={saving} className="btn-accent text-sm">
        {saving ? "Saving..." : "Save Preferences"}
      </button>
    </GlassCard>
  );
}

/* ── Notifications Tab ── */
function NotificationsTab() {
  const [prefs, setPrefs] = useState(() => {
    if (typeof window !== "undefined") {
      const saved = localStorage.getItem("notification-prefs");
      if (saved) return JSON.parse(saved);
    }
    return { portfolio_alerts: true, market_news: true, ai_insights: true, price_targets: false, weekly_digest: true };
  });

  const toggle = (key: string) => {
    const next = { ...prefs, [key]: !prefs[key] };
    setPrefs(next);
    localStorage.setItem("notification-prefs", JSON.stringify(next));
    toast.success("Notification preference updated");
  };

  const items = [
    { key: "portfolio_alerts", label: "Portfolio Alerts", desc: "Rebalance suggestions, large drawdowns" },
    { key: "market_news", label: "Market News", desc: "Breaking news for your watchlist stocks" },
    { key: "ai_insights", label: "AI Insights", desc: "New AI-generated analysis on your holdings" },
    { key: "price_targets", label: "Price Target Alerts", desc: "Notify when stocks hit analyst price targets" },
    { key: "weekly_digest", label: "Weekly Digest", desc: "Summary of portfolio performance each week" },
  ];

  return (
    <GlassCard className="p-6 space-y-1" hoverGlow={false}>
      <h3 className="font-heading font-semibold mb-3">Notification Preferences</h3>
      {items.map((item) => (
        <div key={item.key} className="glass-table-row flex items-center justify-between py-3 px-2 rounded-lg">
          <div>
            <p className="font-medium text-sm">{item.label}</p>
            <p className="text-xs text-muted-foreground">{item.desc}</p>
          </div>
          <button
            onClick={() => toggle(item.key)}
            className={cn(
              "w-11 h-6 rounded-full transition-colors flex items-center px-0.5",
              prefs[item.key] ? "bg-primary" : "bg-muted"
            )}
            aria-label={`Toggle ${item.label}`}
          >
            <div className={cn(
              "w-5 h-5 bg-background rounded-full shadow-sm transition-transform",
              prefs[item.key] ? "translate-x-5" : "translate-x-0"
            )} />
          </button>
        </div>
      ))}
    </GlassCard>
  );
}

/* ── Appearance Tab ── */
function AppearanceTab() {
  const { theme, setTheme: applyNextTheme } = useTheme();

  const applyTheme = (t: string) => {
    applyNextTheme(t);
    toast.success(`Theme set to ${t}`);
  };

  const themes = [
    { id: "light", label: "Light", icon: Sun, desc: "Clean and bright" },
    { id: "dark", label: "Dark", icon: Moon, desc: "Easy on the eyes" },
    { id: "system", label: "System", icon: Palette, desc: "Follow your OS setting" },
  ];

  return (
    <GlassCard className="p-6" hoverGlow={false}>
      <h3 className="font-heading font-semibold mb-4">Theme</h3>
      <div className="grid grid-cols-3 gap-3 stagger-in">
        {themes.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => applyTheme(t.id)}
              className={cn(
                "p-4 rounded-xl border-2 text-center transition-all",
                theme === t.id ? "border-primary bg-primary/5" : "border-transparent glass-card hover:scale-[1.02]"
              )}
            >
              <Icon size={24} weight={theme === t.id ? "fill" : "regular"} className="mx-auto mb-2" />
              <p className="font-medium text-sm">{t.label}</p>
              <p className="text-xs text-muted-foreground">{t.desc}</p>
              {theme === t.id && <CheckCircle size={16} weight="fill" className="text-primary mx-auto mt-2" />}
            </button>
          );
        })}
      </div>
    </GlassCard>
  );
}

/* ── Security Tab ── */
function SecurityTab() {
  const [currentPwd, setCurrentPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [confirmPwd, setConfirmPwd] = useState("");
  const [showPwd, setShowPwd] = useState(false);

  const changeMut = useMutation({
    mutationFn: async () => {
      const resp = await api.post("/auth/change-password", {
        current_password: currentPwd,
        new_password: newPwd,
      });
      return resp.data;
    },
    onSuccess: () => {
      toast.success("Password changed successfully");
      setCurrentPwd(""); setNewPwd(""); setConfirmPwd("");
    },
    onError: () => toast.error("Failed to change password. Check your current password."),
  });

  // ── Validation rules (must match register page / OWASP) ──
  const rules = [
    { label: "At least 12 characters", test: newPwd.length >= 12 },
    { label: "One uppercase letter", test: /[A-Z]/.test(newPwd) },
    { label: "One lowercase letter", test: /[a-z]/.test(newPwd) },
    { label: "One number", test: /[0-9]/.test(newPwd) },
    { label: "One special character (!@#$%…)", test: /[!@#$%^&*(),.?":{}|<>]/.test(newPwd) },
  ];
  const allRulesPass = rules.every((r) => r.test);
  const passwordsMatch = newPwd === confirmPwd;
  const canSubmit = currentPwd && newPwd && allRulesPass && passwordsMatch;

  // Strength meter
  let strength = 0;
  if (newPwd.length >= 12) strength++;
  if (newPwd.length >= 16) strength++;
  if (/[A-Z]/.test(newPwd)) strength++;
  if (/[a-z]/.test(newPwd)) strength++;
  if (/[0-9]/.test(newPwd)) strength++;
  if (/[^A-Za-z0-9]/.test(newPwd)) strength++;
  const strengthLabel = strength <= 2 ? "Weak" : strength <= 4 ? "Medium" : "Strong";
  const strengthColor = strength <= 2 ? "bg-red-500" : strength <= 4 ? "bg-yellow-500" : "bg-green-500";

  return (
    <GlassCard className="p-6 space-y-4" hoverGlow={false}>
      <h3 className="font-heading font-semibold flex items-center gap-2">
        <ShieldCheck size={20} /> Change Password
      </h3>
      <div>
        <label className="text-sm font-medium block mb-1">Current Password</label>
        <div className="relative">
          <input
            type={showPwd ? "text" : "password"}
            className="glass-input w-full pr-10"
            value={currentPwd}
            onChange={(e) => setCurrentPwd(e.target.value)}
          />
          <button
            type="button"
            onClick={() => setShowPwd(!showPwd)}
            className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground"
            aria-label="Toggle password visibility"
          >
            {showPwd ? <EyeSlash size={18} /> : <Eye size={18} />}
          </button>
        </div>
      </div>
      <div>
        <label className="text-sm font-medium block mb-1">New Password</label>
        <input type="password" className="glass-input w-full" value={newPwd} onChange={(e) => setNewPwd(e.target.value)} />
        {/* Strength meter */}
        {newPwd && (
          <div className="mt-2 space-y-2">
            <div className="flex items-center gap-2">
              <div className="flex-1 h-1.5 bg-muted rounded-full overflow-hidden">
                <div className={cn("h-full rounded-full transition-all", strengthColor)} style={{ width: `${(strength / 6) * 100}%` }} />
              </div>
              <span className={cn("text-xs font-medium", strength <= 2 ? "text-red-500" : strength <= 4 ? "text-yellow-500" : "text-green-500")}>
                {strengthLabel}
              </span>
            </div>
            {/* Per-rule checklist */}
            <ul className="space-y-1">
              {rules.map((r) => (
                <li key={r.label} className={cn("text-xs flex items-center gap-1.5", r.test ? "text-green-600" : "text-muted-foreground")}>
                  {r.test ? <CheckCircle size={14} weight="fill" /> : <span className="w-3.5 h-3.5 rounded-full border border-current inline-block" />}
                  {r.label}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <div>
        <label className="text-sm font-medium block mb-1">Confirm New Password</label>
        <input type="password" className="glass-input w-full" value={confirmPwd} onChange={(e) => setConfirmPwd(e.target.value)} />
        {confirmPwd && !passwordsMatch && <p className="text-xs text-red-500 mt-1">Passwords do not match</p>}
      </div>
      <button onClick={() => changeMut.mutate()} disabled={!canSubmit || changeMut.isPending} className="btn-accent text-sm">
        {changeMut.isPending ? "Changing..." : "Change Password"}
      </button>
    </GlassCard>
  );
}
