/* eslint-disable react-hooks/set-state-in-effect */

import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, downloadUrl } from "@/lib/api";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
// Progress bar rendered inline (custom to allow strict color rules)
import { Checkbox } from "@/components/ui/checkbox";
// Tooltip used inside AssumptionCard (confidence + gating)
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import AssumptionCard from "@/components/AssumptionCard";


const GROUP_ORDER = [
  "revenue_drivers",
  "margins_costs",
  "reinvestment",
  "working_capital",
  "cost_of_capital",
  "terminal_assumptions",
  "scenario_controls",
];

const LABELS = {
  revenue_drivers: "Revenue Drivers",
  margins_costs: "Margins & Costs",
  reinvestment: "Reinvestment (Capex)",
  working_capital: "Working Capital",
  cost_of_capital: "Cost of Capital",
  terminal_assumptions: "Terminal Assumptions",
  scenario_controls: "Scenario Controls",
};

function coerceValue(raw) {
  if (raw === "") return "";
  // Keep strings (like Terminal Method) as-is
  if (isNaN(Number(raw))) return raw;
  return Number(raw);
}

export default function AssumptionsPanel({ projectId, mode }) {
  const [scenario, setScenario] = useState("base");
  const [draft, setDraft] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [suggestions, setSuggestions] = useState(null);
  const [selectedSuggestionKeys, setSelectedSuggestionKeys] = useState(() => new Set());

  const toggleSuggestionKey = (k, checked) => {
    setSelectedSuggestionKeys((prev) => {
      const next = new Set(prev);
      if (checked) next.add(k);
      else next.delete(k);
      return next;
    });
  };

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["assumptions", projectId, mode, scenario],
    queryFn: async () => {
      const res = await api.get(
        `/projects/${projectId}/modes/${mode}/assumptions?scenario=${scenario}`,
      );
      return res.data;
    },
  });

  const {
    data: gating,
    isLoading: gatingLoading,
    refetch: refetchGating,
  } = useQuery({
    queryKey: ["gating", projectId, mode, scenario],
    queryFn: async () => {
      const res = await api.get(
        `/projects/${projectId}/modes/${mode}/gating?scenario=${scenario}`,
      );
      return res.data;
    },
  });

  useEffect(() => {
    if (data) {
      setDraft(data);
      setDirty(false);
      setSuggestions(null);
      setSelectedSuggestionKeys(new Set());
    }
  }, [data]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "Escape") {
        setSuggestions(null);
        setSelectedSuggestionKeys(new Set());
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const lockStats = useMemo(() => {
    const groups = draft?.groups || {};
    let total = 0;
    let locked = 0;
    Object.values(groups).forEach((cards) => {
      cards.forEach((c) => {
        total += 1;
        if (c.locked) locked += 1;
      });
    });
    return { total, locked };
  }, [draft]);

  const requiredStats = useMemo(() => {
    const req = gating?.required;
    const total = req?.required_total ?? 0;
    const locked = req?.required_locked ?? 0;
    const filled = req?.required_filled ?? 0;
    const pending = Math.max(0, total - locked);
    const pct = total > 0 ? Math.round((locked / total) * 100) : 0;

    const color = pct === 100 ? "green" : pct >= 50 ? "amber" : "grey";

    return {
      total,
      locked,
      filled,
      pending,
      pct,
      color,
      complete: req?.required_complete === true,
      fillComplete: req?.required_fill_complete === true,
      missingLocked: req?.missing_required_locked || [],
      missingValues: req?.missing_required_values || [],
    };
  }, [gating]);

  const baseComplete = gating?.base_required?.required_complete === true;
  const isFrozen = gating?.frozen === true;

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload = { groups: draft.groups };
      const res = await api.put(
        `/projects/${projectId}/modes/${mode}/assumptions?scenario=${scenario}`,
        payload,
      );
      return res.data;
    },
    onSuccess: async (saved) => {
      setDraft(saved);
      setDirty(false);
      await refetchGating();
    },
  });

  const suggestMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post(
        `/projects/${projectId}/modes/${mode}/assumptions/suggest?scenario=${scenario}`,
        {},
      );
      return res.data;
    },
    onSuccess: (res) => {
      if (res?.status === "ok") {
        setSuggestions(res.suggestions);
        setSelectedSuggestionKeys(new Set());
      }
    },
  });

  const onEditCard = (groupKey, cardKey, patch) => {
    setDraft((prev) => {
      const next = structuredClone(prev);
      const idx = next.groups[groupKey].findIndex((c) => c.key === cardKey);
      if (idx >= 0) {
        const prevCard = next.groups[groupKey][idx];
        const nextCard = { ...prevCard, ...patch };

        // If analyst edits a value that was AI-suggested, mark override (but keep original source)
        if (
          Object.prototype.hasOwnProperty.call(patch, "value") &&
          prevCard?.suggested_value != null &&
          String(patch.value) !== String(prevCard.suggested_value)
        ) {
          nextCard.override_by = "Analyst";
          // keep prior source (AI estimate / report citation) to preserve audit trail
          nextCard.source = prevCard.source || "AI estimate";
        }

        // If analyst types anything (no prior suggestion), mark as analyst input
        if (
          Object.prototype.hasOwnProperty.call(patch, "value") &&
          prevCard?.suggested_value == null
        ) {
          nextCard.source = "Analyst input";
          nextCard.override_by = null;
        }

        next.groups[groupKey][idx] = nextCard;
      }
      return next;
    });
    setDirty(true);
  };

  const applySelectedRanges = () => {
    if (!suggestions || !draft) return;
    if (selectedSuggestionKeys.size === 0) return;

    setDraft((prev) => {
      const next = structuredClone(prev);
      Object.keys(next.groups).forEach((g) => {
        next.groups[g] = next.groups[g].map((c) => {
          if (!selectedSuggestionKeys.has(c.key)) return c;
          const s = suggestions[c.key];
          if (!s) return c;
          // Never overwrite locked values
          if (c.locked) return c;
          return {
            ...c,
            suggested_min: s.suggested_min ?? c.suggested_min,
            suggested_max: s.suggested_max ?? c.suggested_max,
            confidence: s.confidence ?? c.confidence,
            // do not overwrite source if analyst already overrode
            source: c.override_by ? c.source : s.source ?? c.source,
            suggested_value: s.suggested_value,
          };
        });
      });
      return next;
    });

    setDirty(true);
  };

  const lockAll = () => {
    if (!draft) return;
    // Conditional per requirement: only allowed when all required assumptions are filled
    if (!requiredStats.fillComplete) return;

    setDraft((prev) => {
      const next = structuredClone(prev);
      Object.keys(next.groups).forEach((g) => {
        next.groups[g] = next.groups[g].map((c) => {
          if (c.required) return { ...c, locked: true };
          return c;
        });
      });
      return next;
    });
    setDirty(true);
  };

  const exportHref = useMemo(
    () => downloadUrl(`/projects/${projectId}/modes/${mode}/export.xlsx?scenario=${scenario}`),
    [projectId, mode, scenario],
  );

  return (
    <div data-testid="assumptions-panel" className="h-screen flex flex-col">
      <div className="px-5 py-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="text-xs uppercase tracking-wide text-slate-500">
              Assumptions Control Panel
            </div>
            <div
              data-testid="assumptions-panel-title"
              className="mt-1 text-lg font-semibold text-slate-900"
            >
              {mode.toUpperCase()} — {scenario.toUpperCase()}
            </div>
          </div>

          <div className="text-right">
            <div
              data-testid="assumptions-lock-stats"
              className="text-xs text-slate-600"
            >
              Required locked: <span className="font-semibold">{requiredStats.locked}</span>/{requiredStats.total}
            </div>
          </div>
        </div>

        <div className="mt-4">
          <Tabs value={scenario} onValueChange={setScenario}>
            <TabsList data-testid="scenario-tabs" className="grid grid-cols-3">
              <TabsTrigger
                data-testid="scenario-tab-base"
                value="base"
                className="data-[state=active]:bg-white data-[state=active]:shadow-sm font-semibold"
              >
                Base
              </TabsTrigger>
              <TabsTrigger
                data-testid="scenario-tab-bull"
                value="bull"
                disabled={!baseComplete}
                className="text-slate-500 data-[state=active]:text-slate-900"
              >
                Bull
              </TabsTrigger>
              <TabsTrigger
                data-testid="scenario-tab-bear"
                value="bear"
                disabled={!baseComplete}
                className="text-slate-500 data-[state=active]:text-slate-900"
              >
                Bear
              </TabsTrigger>
            </TabsList>
          </Tabs>
          {!baseComplete && scenario !== "base" ? null : null}
          {!baseComplete && (
            <div
              data-testid="scenario-disabled-note"
              className="mt-2 text-xs text-slate-600"
            >
              Bull/Bear scenarios unlock only after Base required assumptions are complete.
            </div>
          )}
        </div>

        <div className="mt-4 space-y-3">
          {/* Panel-level progress indicator (required assumptions) */}
          <div data-testid="required-progress" className="space-y-2">
            <div className="flex items-center justify-between gap-3">
              <div className="text-xs font-semibold text-slate-700">
                Assumptions Locked
              </div>
              <div
                data-testid="required-progress-count"
                className="text-xs text-slate-600"
              >
                {requiredStats.locked} / {requiredStats.total}
              </div>
            </div>
            <div
              data-testid="required-progress-bar"
              className={
                [
                  "h-2 w-full rounded-full overflow-hidden",
                  requiredStats.color === "green"
                    ? "bg-emerald-100"
                    : requiredStats.color === "amber"
                      ? "bg-amber-100"
                      : "bg-slate-200",
                ].join(" ")
              }
            >
              <div
                data-testid="required-progress-bar-indicator"
                className={
                  [
                    "h-full rounded-full",
                    requiredStats.color === "green"
                      ? "bg-emerald-600"
                      : requiredStats.color === "amber"
                        ? "bg-amber-500"
                        : "bg-slate-500",
                  ].join(" ")
                }
                style={{ width: `${requiredStats.pct}%` }}
              />
            </div>
            <div data-testid="required-progress-legend" className="text-[11px] text-slate-500">
              Grey &lt;50% • Amber ≥50% • Green 100%
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              data-testid="assumptions-save-button"
              className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
              onClick={() => saveMutation.mutate()}
              disabled={!dirty || saveMutation.isPending || isLoading || isFrozen}
            >
              Save
            </Button>

            <Button
              data-testid="assumptions-lockall-button"
              variant="secondary"
              className="rounded-full"
              onClick={lockAll}
              disabled={isLoading || isFrozen || !requiredStats.fillComplete}
            >
              {requiredStats.fillComplete ? "Lock All (Ready)" : "Lock All (Incomplete)"}
            </Button>

            <Button
              data-testid="assumptions-suggest-button"
              variant="secondary"
              className="rounded-full"
              onClick={() => suggestMutation.mutate()}
              disabled={suggestMutation.isPending || isLoading}
            >
              Generate Ranges
            </Button>

            <Button
              data-testid="assumptions-apply-suggestions-button"
              variant="secondary"
              className="rounded-full"
              onClick={applySelectedRanges}
              disabled={!suggestions || isLoading || selectedSuggestionKeys.size === 0}
            >
              Apply Selected Ranges
            </Button>

            <a
              data-testid="assumptions-export-link"
              href={exportHref}
              className="inline-flex items-center rounded-full px-4 py-2 text-sm font-semibold bg-white border border-slate-200 text-slate-900 hover:bg-slate-50"
              onClick={async (e) => {
                // Freeze semantics for this version
                e.preventDefault();
                try {
                  await api.post(`/projects/${projectId}/modes/${mode}/freeze?scenario=${scenario}`, {});
                  await refetchGating();
                } catch (_) {
                  // ignore
                }
                window.location.href = exportHref;
              }}
            >
              Export Excel
            </a>
          </div>

          {isFrozen && (
            <div
              data-testid="export-frozen-note"
              className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700"
            >
              Model exported — assumptions frozen for this version • Model Version: {gating?.model_version || "v1.0"}
            </div>
          )}
        </div>

        {(error || saveMutation.isError) && (
          <div className="mt-4">
            <Alert data-testid="assumptions-error-alert" variant="destructive">
              <AlertTitle>Assumptions Error</AlertTitle>
              <AlertDescription>
                Failed to load or save assumptions. Please retry.
              </AlertDescription>
            </Alert>
          </div>
        )}

        {saveMutation.isError && saveMutation.error?.response?.status === 409 && (
          <div className="mt-4">
            <Alert data-testid="assumptions-frozen-alert" className="border-slate-200 bg-slate-50">
              <AlertTitle>Model Version Frozen</AlertTitle>
              <AlertDescription>
                You exported this model version. Assumptions are immutable for v1.0.
              </AlertDescription>
            </Alert>
          </div>
        )}

        {suggestMutation.data?.status === "error" && (
          <div className="mt-4">
            <Alert data-testid="assumptions-suggest-error-alert" variant="destructive">
              <AlertTitle>Suggestion Error</AlertTitle>
              <AlertDescription>{suggestMutation.data.error}</AlertDescription>
            </Alert>
          </div>
        )}

        <Separator className="mt-5" />
      </div>

      <div className="flex-1 overflow-auto px-5 pb-6">
        {isLoading || gatingLoading || !draft ? (
          <div data-testid="assumptions-loading" className="text-sm text-slate-600">
            Loading assumptions…
          </div>
        ) : (
          <>
            {/* Evidence vs input separation */}
            <div
              data-testid="evidence-rule"
              className="mb-4 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
            >
              AI extracts evidence; humans decide inputs.
            </div>

            {/* Data sufficiency summary (read-only) */}
            <Collapsible>
              <div className="flex items-center justify-between">
                <CollapsibleTrigger
                  data-testid="data-coverage-toggle"
                  className="text-xs font-semibold text-[#1E3A8A]"
                >
                  Data Coverage
                </CollapsibleTrigger>
                <div data-testid="data-coverage-mini" className="text-[11px] text-slate-500">
                  Read-only
                </div>
              </div>
              <CollapsibleContent className="mt-2 rounded-xl border border-slate-200 bg-white px-3 py-2">
                <div data-testid="data-coverage-lines" className="space-y-1 text-xs text-slate-700">
                  <div>✔ Historical Financials</div>
                  <div>✔ Capacity Data</div>
                  <div>⚠ Peer List (Manual)</div>
                </div>
              </CollapsibleContent>
            </Collapsible>

            <div className="h-4" />

            <Accordion type="multiple" className="space-y-2" defaultValue={GROUP_ORDER}>
              {GROUP_ORDER.map((g) => (
                <AccordionItem
                  data-testid={`assumptions-group-${g}`}
                  key={g}
                  value={g}
                  className="border border-slate-200/70 rounded-xl bg-white"
                >
                  <AccordionTrigger
                    data-testid={`assumptions-group-trigger-${g}`}
                    className="px-4"
                  >
                    <span className="text-sm font-semibold text-[#1E3A8A]">
                      {LABELS[g]}
                    </span>
                  </AccordionTrigger>
                  <AccordionContent className="px-4 pb-4">
                    {/* Revenue driver dependency hint */}
                    {g === "revenue_drivers" && (
                      <div
                        data-testid="revenue-driver-hint"
                        className="mb-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700"
                      >
                        {mode === "dcf" ? (
                          <>
                            {draft?.groups?.revenue_drivers?.some((c) => c.key === "mw") ? (
                              <div>
                                Revenue = Installed MW × PLF × Tariff
                              </div>
                            ) : (
                              <div>
                                Revenue = Capacity × Utilisation × Realised Price
                              </div>
                            )}
                          </>
                        ) : (
                          <div>Revenue drivers are not used in this mode.</div>
                        )}
                      </div>
                    )}

                    {draft.groups?.[g]?.length ? (
                      <div className="space-y-3">
                        {draft.groups[g].map((c) => {
                          const s = suggestions?.[c.key];
                          const enriched = s
                            ? {
                                ...c,
                                suggested_min: s.suggested_min ?? c.suggested_min,
                                suggested_max: s.suggested_max ?? c.suggested_max,
                                confidence: s.confidence ?? c.confidence,
                                source: c.override_by ? c.source : s.source ?? c.source,
                                suggested_value: s.suggested_value,
                              }
                            : c;

                          const hasSuggestion = !!s;

                          return (
                            <div key={c.key} className="space-y-2">
                              {hasSuggestion && (
                                <div className="flex items-center gap-2">
                                  <Checkbox
                                    data-testid={`suggestion-select-${c.key}`}
                                    checked={selectedSuggestionKeys.has(c.key)}
                                    onCheckedChange={(v) => toggleSuggestionKey(c.key, !!v)}
                                  />
                                  <div
                                    data-testid={`suggestion-select-label-${c.key}`}
                                    className="text-xs text-slate-600"
                                  >
                                    Select range for apply
                                  </div>
                                </div>
                              )}

                              <AssumptionCard
                                card={enriched}
                                requiredMissing={
                                  !!enriched.required &&
                                  (enriched.value == null || String(enriched.value).trim() === "")
                                }
                                onChangeValue={(v) =>
                                  onEditCard(g, c.key, { value: coerceValue(v) })
                                }
                                onToggleLock={(v) => onEditCard(g, c.key, { locked: v })}
                                onApplySuggestion={() =>
                                  onEditCard(g, c.key, {
                                    value:
                                      enriched?.suggested_value != null
                                        ? coerceValue(enriched.suggested_value)
                                        : c.value,
                                  })
                                }
                              />

                              {enriched.required && (
                                <div
                                  data-testid={`not-found-docs-${c.key}`}
                                  className="text-[11px] text-slate-500"
                                >
                                  Not found in uploaded documents — analyst input required
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <div
                        data-testid={`assumptions-group-empty-${g}`}
                        className="text-sm text-slate-600"
                      >
                        No assumptions in this section for this mode.
                      </div>
                    )}
                  </AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          </>
        )}

        <div className="h-6" />

        <Button
          data-testid="assumptions-refresh-button"
          variant="ghost"
          className="text-slate-600"
          onClick={() => refetch()}
        >
          Refresh
        </Button>
      </div>
    </div>
  );
}
