"use client";

import { useState, useEffect, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Sliders,
  ArrowsClockwise,
  ShieldCheck,
  WarningCircle,
  CheckCircle,
  CaretDown,
  Newspaper,
  ChartLineUp,
  Brain,
  Power,
  Prohibit,
} from "@phosphor-icons/react";
import { brokerApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import { useFocusTrap } from "@/hooks/useFocusTrap";

const GICS_SECTORS = [
  "Energy",
  "Materials",
  "Industrials",
  "Consumer Discretionary",
  "Consumer Staples",
  "Health Care",
  "Financials",
  "Information Technology",
  "Communication Services",
  "Utilities",
  "Real Estate",
];

interface RebalanceSettingsProps {
  portfolioId: number;
  portfolioName: string;
}

export function RebalanceSettings({ portfolioId, portfolioName }: RebalanceSettingsProps) {
  const queryClient = useQueryClient();
  const [showFullAutoWarning, setShowFullAutoWarning] = useState(false);
  const [fullAutoAcknowledged, setFullAutoAcknowledged] = useState(false);
  const [isEditing, setIsEditing] = useState(false);

  const closeFullAutoWarning = useCallback(() => setShowFullAutoWarning(false), []);
  const fullAutoDialogRef = useFocusTrap(showFullAutoWarning, closeFullAutoWarning);

  // Fetch current preferences
  const { data: prefs, isLoading } = useQuery({
    queryKey: ["rebalance-prefs", portfolioId],
    queryFn: () => brokerApi.rebalancePrefs(portfolioId),
  });

  // Local form state
  const [mode, setMode] = useState("manual");
  const [frequency, setFrequency] = useState("weekly");
  const [driftThreshold, setDriftThreshold] = useState(0.05);
  const [unsuitableAction, setUnsuitableAction] = useState("ask");
  const [eventTriggers, setEventTriggers] = useState({
    news_signals: true,
    earnings: true,
    sentiment: true,
  });
  const [maxTradeSize, setMaxTradeSize] = useState<number | null>(null);
  const [excludedSectors, setExcludedSectors] = useState<string[]>([]);
  const [isActive, setIsActive] = useState(false);

  // Sync form state with fetched data
  useEffect(() => {
    if (prefs) {
      setMode(prefs.mode);
      setFrequency(prefs.frequency);
      setDriftThreshold(prefs.drift_threshold);
      setUnsuitableAction(prefs.unsuitable_action || "hold");
      setEventTriggers(prefs.event_triggers || { news_signals: true, earnings: true, sentiment: true });
      setMaxTradeSize(prefs.max_trade_size ?? 10000);
      setExcludedSectors(prefs.excluded_sectors || []);
      setIsActive(prefs.is_active ?? true);
    }
  }, [prefs]);

  // Save mutation
  const saveMutation = useMutation({
    mutationFn: () =>
      brokerApi.setRebalancePrefs(portfolioId, {
        mode,
        frequency,
        drift_threshold: driftThreshold,
        unsuitable_action: unsuitableAction,
        event_triggers: eventTriggers,
        max_trade_size: maxTradeSize,
        excluded_sectors: excludedSectors,
        is_active: isActive,
      }),
    onSuccess: () => {
      toast.success("Rebalancing preferences saved");
      queryClient.invalidateQueries({ queryKey: ["rebalance-prefs", portfolioId] });
      setIsEditing(false);
    },
    onError: () => toast.error("Failed to save preferences"),
  });

  // Handle mode change — intercept full_auto with warning dialog
  const handleModeChange = (newMode: string) => {
    if (newMode === "full_auto") {
      setShowFullAutoWarning(true);
      setFullAutoAcknowledged(false);
    } else {
      setMode(newMode);
    }
  };

  const confirmFullAuto = () => {
    if (fullAutoAcknowledged) {
      setMode("full_auto");
      setShowFullAutoWarning(false);
    }
  };

  const toggleSector = (sector: string) => {
    setExcludedSectors((prev) =>
      prev.includes(sector) ? prev.filter((s) => s !== sector) : [...prev, sector]
    );
  };

  if (isLoading) {
    return (
      <div className="bg-card border rounded-xl p-6 animate-pulse">
        <div className="h-6 w-48 bg-muted rounded mb-4" />
        <div className="h-4 w-full bg-muted rounded mb-2" />
        <div className="h-4 w-3/4 bg-muted rounded" />
      </div>
    );
  }

  return (
    <>
      <div className="bg-card border rounded-xl p-6 space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Sliders size={24} weight="duotone" className="text-primary" />
            <div>
              <h3 className="text-lg font-semibold">Rebalancing Settings</h3>
              <p className="text-sm text-muted-foreground">{portfolioName}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {/* Kill switch */}
            <button
              onClick={() => { setIsActive(!isActive); setIsEditing(true); }}
              className={cn(
                "flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors",
                isActive
                  ? "bg-green-500/20 text-green-500 hover:bg-green-500/30"
                  : "bg-red-500/20 text-red-500 hover:bg-red-500/30"
              )}
            >
              <Power size={16} weight="bold" />
              {isActive ? "Active" : "Inactive"}
            </button>
            {!isEditing ? (
              <button
                onClick={() => setIsEditing(true)}
                className="px-4 py-2 text-sm bg-muted hover:bg-muted/80 rounded-lg transition-colors"
              >
                Edit
              </button>
            ) : (
              <div className="flex gap-2">
                <button
                  onClick={() => { setIsEditing(false); /* reset form from prefs */ }}
                  className="px-4 py-2 text-sm bg-muted hover:bg-muted/80 rounded-lg transition-colors"
                >
                  Cancel
                </button>
                <button
                  onClick={() => saveMutation.mutate()}
                  disabled={saveMutation.isPending}
                  className="px-4 py-2 text-sm bg-primary text-primary-foreground hover:bg-primary/90 rounded-lg font-medium transition-colors disabled:opacity-50"
                >
                  {saveMutation.isPending ? "Saving..." : "Save"}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Mode selector */}
        <div>
          <label className="text-sm font-medium mb-2 block">Rebalancing Mode</label>
          <div className="grid grid-cols-3 gap-3">
            {[
              { value: "manual", label: "Manual", desc: "Get notified, approve each trade", icon: "👋" },
              { value: "semi_auto", label: "Semi-Auto", desc: "AI suggests batch trades for your approval", icon: "🤖" },
              { value: "full_auto", label: "Full-Auto", desc: "AI executes trades automatically", icon: "⚡" },
            ].map((m) => (
              <button
                key={m.value}
                disabled={!isEditing}
                onClick={() => handleModeChange(m.value)}
                className={cn(
                  "p-4 rounded-xl border text-left transition-all",
                  mode === m.value
                    ? m.value === "full_auto"
                      ? "border-amber-500 bg-amber-500/10 ring-1 ring-amber-500"
                      : "border-primary bg-primary/10 ring-1 ring-primary"
                    : "border-muted hover:border-muted-foreground/30",
                  !isEditing && "opacity-60 cursor-default"
                )}
              >
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-lg">{m.icon}</span>
                  <span className="font-medium text-sm">{m.label}</span>
                </div>
                <p className="text-xs text-muted-foreground">{m.desc}</p>
              </button>
            ))}
          </div>
        </div>

        {/* Frequency selector */}
        <div className="grid grid-cols-2 gap-6">
          <div>
            <label className="text-sm font-medium mb-2 block">Frequency</label>
            <select
              disabled={!isEditing}
              value={frequency}
              onChange={(e) => setFrequency(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border bg-background text-foreground text-sm disabled:opacity-60"
            >
              <option value="daily">Daily (market close)</option>
              <option value="weekly">Weekly (Friday close)</option>
              <option value="monthly">Monthly (last trading day)</option>
              <option value="off">Off</option>
            </select>
          </div>

          {/* Unsuitable position action */}
          <div>
            <label className="text-sm font-medium mb-2 block">When Position is Unsuitable</label>
            <select
              disabled={!isEditing}
              value={unsuitableAction}
              onChange={(e) => setUnsuitableAction(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border bg-background text-foreground text-sm disabled:opacity-60"
            >
              <option value="ask">Ask me first</option>
              <option value="auto_substitute">Auto-find substitute</option>
              <option value="sell_to_cash">Sell to cash</option>
            </select>
          </div>
        </div>

        {/* Drift threshold slider */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <label className="text-sm font-medium">Drift Threshold</label>
            <span className="text-sm font-mono bg-muted px-2 py-0.5 rounded">
              {(driftThreshold * 100).toFixed(0)}%
            </span>
          </div>
          <input
            type="range"
            disabled={!isEditing}
            min={1}
            max={20}
            step={1}
            value={driftThreshold * 100}
            onChange={(e) => setDriftThreshold(Number(e.target.value) / 100)}
            className="w-full accent-primary disabled:opacity-60"
          />
          <div className="flex justify-between text-xs text-muted-foreground mt-1">
            <span>1% (tight)</span>
            <span>10%</span>
            <span>20% (loose)</span>
          </div>
        </div>

        {/* Max trade size */}
        <div>
          <label className="text-sm font-medium mb-2 block">Max Single Trade Size</label>
          <div className="flex items-center gap-3">
            <span className="text-muted-foreground">$</span>
            <input
              type="number"
              disabled={!isEditing}
              value={maxTradeSize ?? ""}
              onChange={(e) => setMaxTradeSize(e.target.value ? Number(e.target.value) : null)}
              placeholder="No limit"
              min={1}
              className="w-48 px-3 py-2 rounded-lg border bg-background text-foreground text-sm disabled:opacity-60 placeholder:text-muted-foreground"
            />
            <span className="text-xs text-muted-foreground">Leave empty for no limit</span>
          </div>
        </div>

        {/* Event triggers */}
        <div>
          <label className="text-sm font-medium mb-3 block">Event-Driven Triggers</label>
          <div className="flex flex-wrap gap-3">
            {[
              { key: "news_signals", label: "News Signals", icon: <Newspaper size={16} /> },
              { key: "earnings", label: "Earnings Surprises", icon: <ChartLineUp size={16} /> },
              { key: "sentiment", label: "Sentiment Divergence", icon: <Brain size={16} /> },
            ].map((trigger) => (
              <button
                key={trigger.key}
                disabled={!isEditing}
                onClick={() =>
                  setEventTriggers((prev) => ({ ...prev, [trigger.key]: !prev[trigger.key as keyof typeof prev] }))
                }
                className={cn(
                  "flex items-center gap-2 px-4 py-2 rounded-lg border text-sm transition-colors",
                  eventTriggers[trigger.key as keyof typeof eventTriggers]
                    ? "border-primary bg-primary/10 text-primary"
                    : "border-muted text-muted-foreground",
                  !isEditing && "opacity-60 cursor-default"
                )}
              >
                {trigger.icon}
                {trigger.label}
                {eventTriggers[trigger.key as keyof typeof eventTriggers] ? (
                  <CheckCircle weight="fill" size={14} className="text-primary" />
                ) : (
                  <Prohibit size={14} className="text-muted-foreground" />
                )}
              </button>
            ))}
          </div>
        </div>

        {/* Sector exclusions */}
        <div>
          <label className="text-sm font-medium mb-2 block">
            Excluded Sectors
            {excludedSectors.length > 0 && (
              <span className="ml-2 text-xs font-normal text-muted-foreground">
                ({excludedSectors.length} excluded)
              </span>
            )}
          </label>
          <div className="flex flex-wrap gap-2">
            {GICS_SECTORS.map((sector) => (
              <button
                key={sector}
                disabled={!isEditing}
                onClick={() => toggleSector(sector)}
                className={cn(
                  "px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors",
                  excludedSectors.includes(sector)
                    ? "border-red-500 bg-red-500/10 text-red-500"
                    : "border-muted text-muted-foreground hover:border-muted-foreground/30",
                  !isEditing && "opacity-60 cursor-default"
                )}
              >
                {excludedSectors.includes(sector) ? "✕ " : ""}{sector}
              </button>
            ))}
          </div>
        </div>

        {/* Last rebalance info */}
        {prefs?.last_rebalance_at && (
          <div className="text-xs text-muted-foreground border-t pt-4">
            Last rebalance: {new Date(prefs.last_rebalance_at).toLocaleString()}
          </div>
        )}
      </div>

      {/* Full-Auto Warning Dialog */}
      {showFullAutoWarning && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="presentation" onClick={closeFullAutoWarning}>
          <div
            ref={fullAutoDialogRef}
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="full-auto-warning-title"
            className="bg-card border border-amber-500/50 rounded-2xl p-6 max-w-md w-full space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-3">
              <WarningCircle size={28} weight="fill" className="text-amber-500" />
              <h3 id="full-auto-warning-title" className="text-lg font-semibold">Enable Full-Auto Mode</h3>
            </div>
            <div className="space-y-3 text-sm text-muted-foreground">
              <p>
                Full-auto mode allows the system to <strong className="text-foreground">execute trades on your behalf without individual confirmation</strong>.
              </p>
              <p>Safeguards in place:</p>
              <ul className="list-disc list-inside space-y-1 text-xs">
                <li>Max trade size limit (if configured)</li>
                <li>Drift threshold must be exceeded before action</li>
                <li>Sector exclusion list respected</li>
                <li>Kill switch can halt all trading instantly</li>
                <li>Full audit trail of every trade</li>
              </ul>
            </div>
            <label className="flex items-start gap-3 p-3 rounded-lg border border-amber-500/30 bg-amber-500/5 cursor-pointer">
              <input
                type="checkbox"
                checked={fullAutoAcknowledged}
                onChange={(e) => setFullAutoAcknowledged(e.target.checked)}
                className="mt-0.5 accent-amber-500"
              />
              <span className="text-sm">
                I understand that enabling full-auto mode will allow the system to execute trades on my behalf without individual confirmation.
              </span>
            </label>
            <div className="flex gap-3">
              <button
                onClick={() => setShowFullAutoWarning(false)}
                className="flex-1 px-4 py-2 text-sm bg-muted hover:bg-muted/80 rounded-lg transition-colors"
              >
                Cancel
              </button>
              <button
                disabled={!fullAutoAcknowledged}
                onClick={confirmFullAuto}
                className="flex-1 px-4 py-2 text-sm bg-amber-500 text-white hover:bg-amber-600 rounded-lg font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              >
                Enable Full-Auto
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
