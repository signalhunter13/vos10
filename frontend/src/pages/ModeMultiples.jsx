import React, { useMemo } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, downloadUrl } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

function fmt(x) {
  if (x == null || Number.isNaN(Number(x))) return "—";
  return Number(x).toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export default function ModeMultiples() {
  const { projectId } = useParams();

function requiredStatsFromGating(gating) {
  const req = gating?.required;
  const total = req?.required_total ?? 0;
  const locked = req?.required_locked ?? 0;
  const pending = Math.max(0, total - locked);
  return { total, locked, pending, complete: req?.required_complete === true };
}

  const scenario = "base";

  const { data: run, refetch } = useQuery({
    queryKey: ["latest-run", projectId, "multiples", scenario],
    queryFn: async () => {
      const res = await api.get(
        `/projects/${projectId}/modes/multiples/latest-run?scenario=${scenario}`,
      );
      return res.data;
    },
  });

  const { data: gating, refetch: refetchGating } = useQuery({
    queryKey: ["gating", projectId, "multiples", scenario],
    queryFn: async () => {
      const res = await api.get(
        `/projects/${projectId}/modes/multiples/gating?scenario=${scenario}`,
      );
      return res.data;
    },
  });

  const runMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post(
        `/projects/${projectId}/modes/multiples/run?scenario=${scenario}`,
      );
      return res.data;
    },
    onSuccess: async () => {
      await refetch();
      await refetchGating();
    },
  });

  const req = useMemo(() => requiredStatsFromGating(gating), [gating]);
  const runDisabled = !req.complete;

  const exportHref = useMemo(
    () => downloadUrl(`/projects/${projectId}/modes/multiples/export.xlsx?scenario=${scenario}`),
    [projectId],
  );

  return (
    <div data-testid="mode-multiples" className="max-w-5xl">
      <div className="flex items-end justify-between gap-6">
        <div>
          <h1 data-testid="multiples-title" className="text-2xl font-semibold text-slate-900">
            Equity Multiples
          </h1>
          <p data-testid="multiples-subtitle" className="mt-2 text-base text-slate-600">
            Fast cross-check derived from your current price + latest historicals.
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          {!req.complete && (
            <div
              data-testid="multiples-gating-banner"
              className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-slate-800"
            >
              🔒 Model locked: {req.pending} / {req.total} required assumptions pending
            </div>
          )}

          <div className="flex items-center gap-2">
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <span>
                    <Button
                      data-testid="multiples-run-button"
                      className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
                      onClick={() => runMutation.mutate()}
                      disabled={runMutation.isPending || runDisabled}
                    >
                      Run
                    </Button>
                  </span>
                </TooltipTrigger>
                {runDisabled && (
                  <TooltipContent data-testid="multiples-run-disabled-tooltip" className="bg-slate-900 text-white">
                    Lock required assumptions to proceed
                  </TooltipContent>
                )}
              </Tooltip>
            </TooltipProvider>

            <a
              data-testid="multiples-export-link"
              href={exportHref}
              className="inline-flex items-center rounded-full px-4 py-2 text-sm font-semibold bg-white border border-slate-200 text-slate-900 hover:bg-slate-50"
              onClick={async () => {
                try {
                  await api.post(`/projects/${projectId}/modes/multiples/freeze?scenario=${scenario}`, {});
                  await refetchGating();
                } catch (_) {
                  // ignore
                }
              }}
            >
              Export Excel
            </a>
          </div>

          {gating?.frozen && (
            <div
              data-testid="multiples-frozen-note"
              className="text-[11px] text-slate-600"
            >
              Model exported — assumptions frozen for this version • Model Version: {gating?.model_version || "v1.0"}
            </div>
          )}
        </div>
      </div>

      {run?.status === "failed" && (
        <div className="mt-6">
          <Alert data-testid="multiples-run-failed" className="border-amber-200 bg-amber-50">
            <AlertTitle>Cannot Run</AlertTitle>
            <AlertDescription>
              <div className="text-sm text-slate-700">
                {run?.validation?.notes?.[0] || "Missing required inputs."}
              </div>
              <div data-testid="multiples-missing-locked" className="mt-2 text-xs text-slate-600">
                Missing locked assumptions: {(run?.validation?.missing_locked || []).join(", ")}
              </div>
            </AlertDescription>
          </Alert>
        </div>
      )}

      {run?.status === "success" && (
        <div className="mt-6 grid grid-cols-1 md:grid-cols-4 gap-4">
          <Card data-testid="multiples-out-price" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="multiples-out-price-title">Price</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="multiples-out-price-value" className="text-2xl font-semibold text-slate-900">
                {fmt(run?.results?.headline?.price)}
              </div>
            </CardContent>
          </Card>

          <Card data-testid="multiples-out-mktcap" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="multiples-out-mktcap-title">Market Cap</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="multiples-out-mktcap-value" className="text-2xl font-semibold text-slate-900">
                {fmt(run?.results?.headline?.market_cap)}
              </div>
            </CardContent>
          </Card>

          <Card data-testid="multiples-out-ev" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="multiples-out-ev-title">Enterprise Value</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="multiples-out-ev-value" className="text-2xl font-semibold text-slate-900">
                {fmt(run?.results?.headline?.enterprise_value)}
              </div>
            </CardContent>
          </Card>

          <Card data-testid="multiples-out-evebitda" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="multiples-out-evebitda-title">EV/EBITDA</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="multiples-out-evebitda-value" className="text-2xl font-semibold text-slate-900">
                {run?.results?.headline?.ev_ebitda == null
                  ? "—"
                  : Number(run.results.headline.ev_ebitda).toFixed(2)}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <div className="mt-6">
        <Card data-testid="multiples-note-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="multiples-note-title">Notes</CardTitle>
          </CardHeader>
          <CardContent>
            <div data-testid="multiples-note" className="text-sm text-slate-700 leading-relaxed">
              This mode is a quick read-only cross-check. It uses your latest historical EBIT and D&A to approximate EBITDA.
              Lock <span className="font-semibold">Current Price</span> in the assumptions panel before running.
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
