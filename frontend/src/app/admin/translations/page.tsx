"use client";

import { useState, useMemo, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  MagnifyingGlass,
  FloppyDisk,
  CheckCircle,
  WarningCircle,
  Globe,
  Translate,
  ArrowClockwise,
  CircleNotch,
  Pencil,
  Eye,
  FunnelSimple,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import { i18nApi } from "@/lib/api";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { cn } from "@/lib/utils";
import { PageHeader, GlassCard, SectionHeader } from "@/components/ui/GlassCard";
import type { TranslationCoverageLocale } from "@/types/api";

export default function AdminTranslationsPage() {
  return (
    <AuthGuard>
      <TranslationsContent />
    </AuthGuard>
  );
}

type FilterMode = "all" | "missing" | "unreviewed";

function TranslationsContent() {
  const queryClient = useQueryClient();
  const [selectedLocale, setSelectedLocale] = useState("es");
  const [searchQuery, setSearchQuery] = useState("");
  const [filterMode, setFilterMode] = useState<FilterMode>("all");
  const [editedKeys, setEditedKeys] = useState<Record<string, string>>({});

  // Fetch coverage report
  const { data: coverage, isLoading: coverageLoading } = useQuery({
    queryKey: ["translation-coverage"],
    queryFn: i18nApi.getCoverage,
    staleTime: 60000,
  });

  // Fetch reference (English) translations
  const { data: enTranslations } = useQuery({
    queryKey: ["translations", "en"],
    queryFn: () => i18nApi.getTranslations("en"),
    staleTime: 300000,
  });

  // Fetch selected locale translations
  const { data: localeTranslations, isLoading: translationsLoading } = useQuery({
    queryKey: ["translations", selectedLocale],
    queryFn: () => i18nApi.getTranslations(selectedLocale),
    staleTime: 60000,
    enabled: selectedLocale !== "en",
  });

  // Save mutation
  const saveMutation = useMutation({
    mutationFn: () =>
      i18nApi.updateTranslations(selectedLocale, editedKeys, true),
    onSuccess: (result) => {
      toast.success(`Saved ${result.total_submitted} translations for ${selectedLocale.toUpperCase()}`);
      setEditedKeys({});
      queryClient.invalidateQueries({ queryKey: ["translations", selectedLocale] });
      queryClient.invalidateQueries({ queryKey: ["translation-coverage"] });
    },
    onError: () => {
      toast.error("Failed to save translations");
    },
  });

  // Flatten nested translation dict to dot-notation for display
  const flattenDict = useCallback((obj: Record<string, unknown>, prefix = ""): Record<string, string> => {
    const result: Record<string, string> = {};
    for (const [k, v] of Object.entries(obj)) {
      const fullKey = prefix ? `${prefix}.${k}` : k;
      if (v && typeof v === "object" && !Array.isArray(v)) {
        Object.assign(result, flattenDict(v as Record<string, unknown>, fullKey));
      } else {
        result[fullKey] = String(v ?? "");
      }
    }
    return result;
  }, []);

  // Get flat keys for display
  const enFlat = useMemo(
    () => (enTranslations?.translations ? flattenDict(enTranslations.translations as Record<string, unknown>) : {}),
    [enTranslations, flattenDict]
  );

  const localeFlat = useMemo(
    () => (localeTranslations?.translations ? flattenDict(localeTranslations.translations as Record<string, unknown>) : {}),
    [localeTranslations, flattenDict]
  );

  // Current locale coverage data
  const localeCoverage = coverage?.locales?.find(
    (l: TranslationCoverageLocale) => l.code === selectedLocale
  );

  // Build displayable translation rows
  const allKeys = useMemo(() => {
    const keys = Object.keys(enFlat);
    return keys.sort();
  }, [enFlat]);

  // Apply filters
  const filteredKeys = useMemo(() => {
    let keys = allKeys;

    // Filter by mode
    if (filterMode === "missing") {
      const missingSet = new Set(localeCoverage?.missing_keys ?? []);
      keys = keys.filter((k) => missingSet.has(k) || !localeFlat[k]);
    }
    // "unreviewed" filter would need per-key review status from API — show all for now

    // Filter by search
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      keys = keys.filter(
        (k) =>
          k.toLowerCase().includes(q) ||
          enFlat[k]?.toLowerCase().includes(q) ||
          localeFlat[k]?.toLowerCase().includes(q)
      );
    }

    return keys;
  }, [allKeys, filterMode, searchQuery, enFlat, localeFlat, localeCoverage]);

  const handleKeyEdit = (key: string, value: string) => {
    setEditedKeys((prev) => ({ ...prev, [key]: value }));
  };

  const hasUnsavedChanges = Object.keys(editedKeys).length > 0;

  return (
    <AuthenticatedLayout titleKey="admin.title">
      <div className="min-h-screen bg-background">
        <main className="container mx-auto px-4 py-8">
          {/* Header */}
          <PageHeader
            title="Translation Editor"
            subtitle="Manage translations across all supported locales"
            actions={
              hasUnsavedChanges ? (
                <button
                  onClick={() => saveMutation.mutate()}
                  disabled={saveMutation.isPending}
                  className="btn-accent flex items-center gap-2"
                >
                  {saveMutation.isPending ? (
                    <CircleNotch size={16} className="animate-spin" />
                  ) : (
                    <FloppyDisk size={16} weight="bold" />
                  )}
                  Save {Object.keys(editedKeys).length} Changes
                </button>
              ) : undefined
            }
          />

          {/* Coverage Cards */}
          {coverageLoading ? (
            <div className="flex justify-center py-8">
              <CircleNotch size={24} className="animate-spin text-primary" />
            </div>
          ) : (
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-6 stagger-in">
              {coverage?.locales?.map((loc: TranslationCoverageLocale) => (
                <button
                  key={loc.code}
                  onClick={() => {
                    if (loc.code !== "en") {
                      setSelectedLocale(loc.code);
                      setEditedKeys({});
                    }
                  }}
                  className={cn(
                    "glass-card rounded-2xl p-4 text-left transition-all",
                    loc.code === selectedLocale && "ring-2 ring-primary",
                    loc.code === "en" && "opacity-60 cursor-default"
                  )}
                >
                  <div className="flex items-center gap-2 mb-2">
                    <Globe size={16} className="text-muted-foreground" />
                    <span className="font-semibold text-sm">{loc.label}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="flex-1 h-2 bg-muted rounded-full overflow-hidden">
                      <div
                        className={cn(
                          "h-full rounded-full transition-all",
                          loc.coverage_pct >= 95
                            ? "bg-green-500"
                            : loc.coverage_pct >= 80
                              ? "bg-amber-500"
                              : "bg-red-500"
                        )}
                        style={{ width: `${Math.min(loc.coverage_pct, 100)}%` }}
                      />
                    </div>
                    <span className="text-xs font-mono text-muted-foreground">
                      {loc.coverage_pct}%
                    </span>
                  </div>
                  {loc.missing_count > 0 && (
                    <p className="text-xs text-amber-500 mt-1">
                      {loc.missing_count} missing
                    </p>
                  )}
                  {loc.unreviewed_count > 0 && (
                    <p className="text-xs text-blue-500 mt-1">
                      {loc.unreviewed_count} unreviewed
                    </p>
                  )}
                </button>
              ))}
            </div>
          )}

          {/* Toolbar */}
          <div className="flex flex-col sm:flex-row gap-3 mb-4">
            <div className="relative flex-1">
              <MagnifyingGlass
                size={16}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              />
              <input
                type="text"
                placeholder="Search keys or translations..."
                className="glass-input pl-10 w-full"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => setFilterMode("all")}
                className={cn(
                  "btn-icon px-3 py-2 text-sm flex items-center gap-1.5",
                  filterMode === "all" && "bg-primary text-primary-foreground"
                )}
              >
                <Eye size={14} /> All
              </button>
              <button
                onClick={() => setFilterMode("missing")}
                className={cn(
                  "btn-icon px-3 py-2 text-sm flex items-center gap-1.5",
                  filterMode === "missing" && "bg-amber-500 text-white"
                )}
              >
                <WarningCircle size={14} /> Missing
              </button>
              <button
                onClick={() => setFilterMode("unreviewed")}
                className={cn(
                  "btn-icon px-3 py-2 text-sm flex items-center gap-1.5",
                  filterMode === "unreviewed" && "bg-blue-500 text-white"
                )}
              >
                <FunnelSimple size={14} /> Unreviewed
              </button>
              <button
                onClick={() => {
                  queryClient.invalidateQueries({ queryKey: ["translations"] });
                  queryClient.invalidateQueries({ queryKey: ["translation-coverage"] });
                  toast.info("Refreshing translations...");
                }}
                className="btn-icon px-3 py-2 text-sm"
              >
                <ArrowClockwise size={14} />
              </button>
            </div>
          </div>

          {/* Stats Bar */}
          <div className="flex items-center gap-4 text-sm text-muted-foreground mb-4">
            <span>
              Showing <strong className="text-foreground">{filteredKeys.length}</strong> of{" "}
              {allKeys.length} keys
            </span>
            {hasUnsavedChanges && (
              <span className="text-amber-500 font-medium">
                {Object.keys(editedKeys).length} unsaved changes
              </span>
            )}
          </div>

          {/* Translation Table */}
          <GlassCard className="overflow-hidden" hoverGlow={false}>
            {translationsLoading ? (
              <div className="flex justify-center py-12">
                <CircleNotch size={24} className="animate-spin text-primary" />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-muted/30 backdrop-blur-sm">
                    <tr>
                      <th className="text-left px-4 py-3 font-medium text-muted-foreground w-1/4">
                        Key
                      </th>
                      <th className="text-left px-4 py-3 font-medium text-muted-foreground w-[37.5%]">
                        English (Reference)
                      </th>
                      <th className="text-left px-4 py-3 font-medium text-muted-foreground w-[37.5%]">
                        {coverage?.locales?.find((l: TranslationCoverageLocale) => l.code === selectedLocale)?.label || selectedLocale.toUpperCase()}
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {filteredKeys.slice(0, 200).map((key) => {
                      const enValue = enFlat[key] || "";
                      const currentValue = editedKeys[key] ?? localeFlat[key] ?? "";
                      const isMissing = !localeFlat[key] && !editedKeys[key];
                      const isEdited = key in editedKeys;

                      return (
                        <tr
                          key={key}
                          className={cn(
                            "glass-table-row",
                            isMissing && "bg-amber-500/5",
                            isEdited && "bg-blue-500/5"
                          )}
                        >
                          <td className="px-4 py-2">
                            <code className="text-xs font-mono text-muted-foreground break-all">
                              {key}
                            </code>
                          </td>
                          <td className="px-4 py-2 text-muted-foreground">
                            {enValue}
                          </td>
                          <td className="px-4 py-2">
                            <div className="flex items-center gap-2">
                              <input
                                type="text"
                                value={currentValue}
                                onChange={(e) => handleKeyEdit(key, e.target.value)}
                                placeholder={isMissing ? "Missing — enter translation" : ""}
                                className={cn(
                                  "w-full px-2 py-1 rounded border bg-transparent text-sm",
                                  isMissing
                                    ? "border-amber-500/50 placeholder:text-amber-400"
                                    : isEdited
                                      ? "border-blue-500/50"
                                      : "border-transparent hover:border-border focus:border-primary"
                                )}
                              />
                              {isEdited && (
                                <Pencil size={14} className="text-blue-500 shrink-0" />
                              )}
                              {isMissing && (
                                <WarningCircle size={14} className="text-amber-500 shrink-0" />
                              )}
                              {!isMissing && !isEdited && currentValue && (
                                <CheckCircle size={14} className="text-green-500 shrink-0" />
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                {filteredKeys.length > 200 && (
                  <div className="px-4 py-3 text-sm text-muted-foreground text-center bg-muted/30">
                    Showing first 200 of {filteredKeys.length} keys. Use search to narrow results.
                  </div>
                )}
                {filteredKeys.length === 0 && (
                  <div className="px-4 py-12 text-center text-muted-foreground">
                    No translation keys match your filters.
                  </div>
                )}
              </div>
            )}
          </GlassCard>
        </main>
      </div>
    </AuthenticatedLayout>
  );
}
