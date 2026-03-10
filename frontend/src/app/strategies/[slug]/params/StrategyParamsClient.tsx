"use client";

import { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Sliders,
  FloppyDisk,
  Play,
  CaretDown,
  Spinner,
  Trash,
  Info,
} from "@phosphor-icons/react";
import { useAuthStore } from "@/lib/api";
import { useTranslation } from "@/lib/i18n";
import { GlassCard } from "@/components/ui/GlassCard";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "https://api.strategy-investor.com";

/* ------------------------------------------------------------------ */
/* Types                                                               */
/* ------------------------------------------------------------------ */

interface ParamDef {
  type: "range" | "select" | "boolean";
  label: string;
  description: string;
  default: number | string | boolean;
  min?: number;
  max?: number;
  step?: number;
  options?: string[];
}

interface Preset {
  id: number;
  strategy_id: number;
  name: string;
  description: string | null;
  parameter_values: Record<string, number | string | boolean>;
  is_default: boolean;
  created_by_user_id: number | null;
  created_at: string | null;
}

/* ------------------------------------------------------------------ */
/* Sub-components                                                      */
/* ------------------------------------------------------------------ */

function RangeParam({
  paramKey,
  def,
  value,
  onChange,
}: {
  paramKey: string;
  def: ParamDef;
  value: number;
  onChange: (key: string, val: number) => void;
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <label
          htmlFor={paramKey}
          className="text-sm font-medium text-foreground"
        >
          {def.label}
        </label>
        <span className="text-sm font-semibold text-primary">{value}</span>
      </div>
      <input
        id={paramKey}
        type="range"
        min={def.min ?? 0}
        max={def.max ?? 100}
        step={def.step ?? 1}
        value={value}
        onChange={(e) => onChange(paramKey, Number(e.target.value))}
        className="w-full accent-primary"
      />
      <div className="flex justify-between text-xs text-muted-foreground">
        <span>{def.min}</span>
        <span>{def.max}</span>
      </div>
      <p className="text-xs text-muted-foreground">
        {def.description}
      </p>
    </div>
  );
}

function SelectParam({
  paramKey,
  def,
  value,
  onChange,
}: {
  paramKey: string;
  def: ParamDef;
  value: string;
  onChange: (key: string, val: string) => void;
}) {
  return (
    <div className="space-y-2">
      <label
        htmlFor={paramKey}
        className="block text-sm font-medium text-foreground"
      >
        {def.label}
      </label>
      <select
        id={paramKey}
        value={value}
        onChange={(e) => onChange(paramKey, e.target.value)}
        className="glass-input w-full px-3 py-2 text-sm"
      >
        {(def.options ?? []).map((opt) => (
          <option key={opt} value={opt}>
            {opt.charAt(0).toUpperCase() + opt.slice(1)}
          </option>
        ))}
      </select>
      <p className="text-xs text-muted-foreground">
        {def.description}
      </p>
    </div>
  );
}

function BooleanParam({
  paramKey,
  def,
  value,
  onChange,
}: {
  paramKey: string;
  def: ParamDef;
  value: boolean;
  onChange: (key: string, val: boolean) => void;
}) {
  return (
    <div className="flex items-center justify-between">
      <div>
        <p className="text-sm font-medium text-foreground">
          {def.label}
        </p>
        <p className="text-xs text-muted-foreground">
          {def.description}
        </p>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={value}
        onClick={() => onChange(paramKey, !value)}
        className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors ${
          value ? "bg-primary" : "bg-muted"
        }`}
      >
        <span
          className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow transition ${
            value ? "translate-x-5" : "translate-x-0"
          }`}
        />
      </button>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Save Preset Modal                                                   */
/* ------------------------------------------------------------------ */

function SavePresetModal({
  open,
  onClose,
  onSave,
  saving,
}: {
  open: boolean;
  onClose: () => void;
  onSave: (name: string, description: string) => void;
  saving: boolean;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const { t } = useTranslation();

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="w-full max-w-md glass-card rounded-2xl p-6 shadow-xl">
        <h3 className="mb-4 text-lg font-semibold text-foreground">
          {t("strategy_params.save_preset")}
        </h3>
        <div className="space-y-3">
          <input
            placeholder={t("strategy_params.preset_name")}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="glass-input w-full px-3 py-2 text-sm"
          />
          <textarea
            placeholder={t("strategy_params.preset_description")}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={2}
            className="glass-input w-full px-3 py-2 text-sm"
          />
        </div>
        <div className="mt-4 flex justify-end gap-2">
          <button
            onClick={onClose}
            className="rounded-lg px-4 py-2 text-sm text-muted-foreground hover:bg-muted/50"
          >
            {t("common.cancel")}
          </button>
          <button
            onClick={() => onSave(name, description)}
            disabled={!name.trim() || saving}
            className="btn-accent flex items-center gap-2 px-4 py-2 text-sm font-medium disabled:opacity-50"
          >
            {saving && <Spinner className="animate-spin" size={16} />}
            {t("common.save")}
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Main Client Component                                               */
/* ------------------------------------------------------------------ */

function StrategyParamsClient({ slug }: { slug: string }) {
  const { token } = useAuthStore();
  const { t } = useTranslation();

  const [parameters, setParameters] = useState<Record<string, ParamDef>>({});
  const [values, setValues] = useState<
    Record<string, number | string | boolean>
  >({});
  const [presets, setPresets] = useState<Preset[]>([]);
  const [strategyName, setStrategyName] = useState("");
  const [loading, setLoading] = useState(true);
  const [showSaveModal, setShowSaveModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [presetDropdownOpen, setPresetDropdownOpen] = useState(false);

  /* Fetch parameters + presets */
  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [paramsRes, presetsRes] = await Promise.all([
        fetch(`${API_URL}/api/v1/strategies/${slug}/parameters`),
        fetch(`${API_URL}/api/v1/strategies/${slug}/presets`),
      ]);
      if (paramsRes.ok) {
        const pData = await paramsRes.json();
        const paramDefs = (pData.parameters ?? {}) as Record<string, ParamDef>;
        setParameters(paramDefs);
        setStrategyName(pData.strategy_slug ?? slug);
        // initialise values from defaults
        const init: Record<string, number | string | boolean> = {};
        for (const [k, def] of Object.entries(paramDefs)) {
          init[k] = def.default;
        }
        setValues(init);
      }
      if (presetsRes.ok) {
        const prData = await presetsRes.json();
        setPresets(prData.presets ?? []);
      }
    } catch {
      /* ignore fetch errors in static export */
    } finally {
      setLoading(false);
    }
  }, [slug]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  /* Handlers */
  const handleChange = (key: string, val: number | string | boolean) => {
    setValues((prev) => ({ ...prev, [key]: val }));
  };

  const loadPreset = (preset: Preset) => {
    setValues((prev) => ({ ...prev, ...preset.parameter_values }));
    setPresetDropdownOpen(false);
  };

  const handleSavePreset = async (name: string, description: string) => {
    if (!token) return;
    setSaving(true);
    try {
      const res = await fetch(
        `${API_URL}/api/v1/strategies/${slug}/presets`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            name,
            description,
            parameter_values: values,
          }),
        }
      );
      if (res.ok) {
        const data = await res.json();
        setPresets((prev) => [...prev, data.preset]);
        setShowSaveModal(false);
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDeletePreset = async (presetId: number) => {
    if (!token) return;
    await fetch(
      `${API_URL}/api/v1/strategies/${slug}/presets/${presetId}`,
      {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      }
    );
    setPresets((prev) => prev.filter((p) => p.id !== presetId));
  };

  const resetDefaults = () => {
    const init: Record<string, number | string | boolean> = {};
    for (const [k, def] of Object.entries(parameters)) {
      init[k] = def.default;
    }
    setValues(init);
  };

  /* Build backtest URL with encoded params */
  const backtestHref = `/strategies/${slug}?tab=backtest&params=${encodeURIComponent(JSON.stringify(values))}`;

  /* ---------------------------------------------------------------- */
  /* Render                                                            */
  /* ---------------------------------------------------------------- */

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <Spinner className="animate-spin text-primary" size={32} />
      </div>
    );
  }

  const paramEntries = Object.entries(parameters);

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-4 sm:p-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Link
          href={`/strategies/${slug}`}
          className="rounded-lg p-2 hover:bg-muted/50"
        >
          <ArrowLeft size={20} />
        </Link>
        <div>
          <h1 className="text-xl font-bold sm:text-2xl">
            <Sliders className="mr-2 inline" size={24} weight="duotone" />
            {t("strategy_params.title")}
          </h1>
          <p className="text-sm text-muted-foreground">{strategyName}</p>
        </div>
      </div>

      {/* Info banner */}
      {paramEntries.length === 0 && (
        <GlassCard className="flex items-start gap-3 border-primary/20 bg-primary/5 p-4" hoverGlow={false}>
          <Info size={20} className="mt-0.5 shrink-0 text-blue-500" />
          <p className="text-sm text-primary">
            {t("strategy_params.no_params")}
          </p>
        </GlassCard>
      )}

      {/* Preset selector */}
      {presets.length > 0 && (
        <div className="relative">
          <button
            onClick={() => setPresetDropdownOpen(!presetDropdownOpen)}
            className="flex items-center gap-2 glass-card rounded-2xl px-4 py-2 text-sm hover:bg-muted/50"
          >
            {t("strategy_params.load_preset")}
            <CaretDown size={14} />
          </button>
          {presetDropdownOpen && (
            <div className="absolute z-10 mt-1 w-72 glass-card rounded-2xl shadow-lg overflow-hidden">
              {presets.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between border-b border-border px-4 py-2 last:border-b-0 glass-table-row"
                >
                  <button
                    onClick={() => loadPreset(p)}
                    className="text-left text-sm hover:text-primary"
                  >
                    <span className="font-medium text-foreground">{p.name}</span>
                    {p.is_default && (
                      <span className="ml-1 text-xs text-muted-foreground">
                        (default)
                      </span>
                    )}
                  </button>
                  {p.created_by_user_id && (
                    <button
                      onClick={() => handleDeletePreset(p.id)}
                      className="text-muted-foreground hover:text-destructive"
                    >
                      <Trash size={14} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Parameter controls */}
      {paramEntries.length > 0 && (
        <div className="space-y-5 glass-card rounded-2xl p-5">
          {paramEntries.map(([key, def]) => {
            if (def.type === "range") {
              return (
                <RangeParam
                  key={key}
                  paramKey={key}
                  def={def}
                  value={(values[key] as number) ?? (def.default as number)}
                  onChange={handleChange}
                />
              );
            }
            if (def.type === "select") {
              return (
                <SelectParam
                  key={key}
                  paramKey={key}
                  def={def}
                  value={(values[key] as string) ?? (def.default as string)}
                  onChange={handleChange}
                />
              );
            }
            if (def.type === "boolean") {
              return (
                <BooleanParam
                  key={key}
                  paramKey={key}
                  def={def}
                  value={
                    (values[key] as boolean) ?? (def.default as boolean)
                  }
                  onChange={handleChange}
                />
              );
            }
            return null;
          })}
        </div>
      )}

      {/* Actions */}
      {paramEntries.length > 0 && (
        <div className="flex flex-wrap gap-3">
          <Link
            href={backtestHref}
            className="btn-accent flex items-center gap-2 px-5 py-2.5 text-sm font-medium"
          >
            <Play size={16} weight="fill" />
            {t("strategy_params.run_backtest")}
          </Link>
          <button
            onClick={() => setShowSaveModal(true)}
            disabled={!token}
            className="flex items-center gap-2 glass-card rounded-2xl px-5 py-2.5 text-sm font-medium hover:bg-muted/50 disabled:opacity-50"
          >
            <FloppyDisk size={16} />
            {t("strategy_params.save_preset")}
          </button>
          <button
            onClick={resetDefaults}
            className="rounded-lg px-5 py-2.5 text-sm text-muted-foreground hover:bg-muted/50"
          >
            {t("strategy_params.reset_defaults")}
          </button>
        </div>
      )}

      {/* Save modal */}
      <SavePresetModal
        open={showSaveModal}
        onClose={() => setShowSaveModal(false)}
        onSave={handleSavePreset}
        saving={saving}
      />
    </div>
  );
}

export default StrategyParamsClient;
