import React, { useEffect, useMemo } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, downloadUrl } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

function fmtMoney(x) {
  if (x == null || Number.isNaN(Number(x))) return "—";
  const n = Number(x);
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 });
}


function requiredStatsFromGating(gating) {
  const req = gating?.required;
  const total = req?.required_total ?? 0;
  const locked = req?.required_locked ?? 0;
  const pending = Math.max(0, total - locked);
  return { total, locked, pending, complete: req?.required_complete === true };
}

export default function ModeDCF() {
  const { projectId } = useParams();
  const scenario = "base";

  const { data: run, refetch } = useQuery({
    queryKey: ["latest-run", projectId, "dcf", scenario],
    queryFn: async () => {
      const res = await api.get(
        `/projects/${projectId}/modes/dcf/latest-run?scenario=${scenario}`,
      );
      return res.data;
    },
  });

  const { data: gating, refetch: refetchGating } = useQuery({
    queryKey: ["gating", projectId, "dcf", scenario],
    queryFn: async () => {
      const res = await api.get(
        `/projects/${projectId}/modes/dcf/gating?scenario=${scenario}`,
      );
      return res.data;
    },
  });

  const runMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post(
        `/projects/${projectId}/modes/dcf/run?scenario=${scenario}`,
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

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
        if (!runDisabled) runMutation.mutate();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [runDisabled, runMutation]);

  const exportHref = useMemo(
    () => downloadUrl(`/projects/${projectId}/modes/dcf/export.xlsx?scenario=${scenario}`),
    [projectId],
  );

  const headline = run?.results?.headline;

  return (
    <div data-testid="mode-dcf" className="max-w-5xl">
      <div className="flex items-end justify-between gap-6">
        <div>
          <h1 data-testid="dcf-title" className="text-2xl font-semibold text-slate-900">
            DCF (FCFF)
          </h1>
          <p data-testid="dcf-subtitle" className="mt-2 text-base text-slate-600">
            Run is gated on locked assumptions. Output is a clean Excel model with auditable formulas.
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          {!req.complete && (
            <div
              data-testid="dcf-gating-banner"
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
                      data-testid="dcf-run-button"
                      className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
                      onClick={() => runMutation.mutate()}
                      disabled={runMutation.isPending || runDisabled}
                    >
                      Run Model
                    </Button>
                  </span>
                </TooltipTrigger>
                {runDisabled && (
                  <TooltipContent data-testid="dcf-run-disabled-tooltip" className="bg-slate-900 text-white">
                    Lock required assumptions to proceed
                  </TooltipContent>
                )}
              </Tooltip>
            </TooltipProvider>

            <a
              data-testid="dcf-export-link"
              href={exportHref}
              className="inline-flex items-center rounded-full px-4 py-2 text-sm font-semibold bg-white border border-slate-200 text-slate-900 hover:bg-slate-50"
              onClick={async () => {
                try {
                  await api.post(`/projects/${projectId}/modes/dcf/freeze?scenario=${scenario}`, {});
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
              data-testid="dcf-frozen-note"
              className="text-[11px] text-slate-600"
            >
              Model exported — assumptions frozen for this version • Model Version: {gating?.model_version || "v1.0"}
            </div>
          )}
        </div>
      </div>

      {run?.status === "failed" && (
        <div className="mt-6">
          <Alert data-testid="dcf-run-failed" className="border-amber-200 bg-amber-50">
            <AlertTitle>Cannot Run</AlertTitle>
            <AlertDescription>
              <div className="text-sm text-slate-700">
                {run?.validation?.notes?.[0] || "Missing required inputs."}
              </div>
              <div data-testid="dcf-missing-locked" className="mt-2 text-xs text-slate-600">
                Missing locked assumptions: {(run?.validation?.missing_locked || []).join(", ")}
              </div>
            </AlertDescription>
          </Alert>
        </div>
      )}

      {run?.status === "success" && (
        <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-4">
          <Card data-testid="dcf-output-per-share" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="dcf-output-per-share-title">Equity Value / Share</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="dcf-output-per-share-value" className="text-2xl font-semibold text-slate-900">
                {headline?.equity_value_per_share == null
                  ? "—"
                  : Number(headline.equity_value_per_share).toLocaleString(undefined, {
                      maximumFractionDigits: 2,
                    })}
              </div>
              <div data-testid="dcf-output-per-share-note" className="text-xs text-slate-500 mt-1">
                Requires latest shares to be meaningful.
              </div>
            </CardContent>
          </Card>

          <Card data-testid="dcf-output-ev" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="dcf-output-ev-title">Enterprise Value</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="dcf-output-ev-value" className="text-2xl font-semibold text-slate-900">
                {fmtMoney(headline?.enterprise_value)}
              </div>
              <div data-testid="dcf-output-ev-note" className="text-xs text-slate-500 mt-1">
                PV(FCFF) + PV(Terminal)
              </div>
            </CardContent>
          </Card>

          <Card data-testid="dcf-output-wacc" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="dcf-output-wacc-title">WACC</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="dcf-output-wacc-value" className="text-2xl font-semibold text-slate-900">
                {headline?.wacc == null
                  ? "—"
                  : `${(Number(headline.wacc) * 100).toFixed(2)}%`}
              </div>
              <div data-testid="dcf-output-wacc-note" className="text-xs text-slate-500 mt-1">
                Bottom-up (rf, ERP, beta, debt weight)
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <div className="mt-6">
        <Card data-testid="dcf-process-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="dcf-process-title">Workflow</CardTitle>
          </CardHeader>
          <CardContent>
            <ol data-testid="dcf-process-steps" className="list-decimal ml-6 space-y-2 text-sm text-slate-700">
              <li>Enter Historicals (latest revenue is required).</li>
              <li>In the Assumptions Panel (right), edit values and lock required cards.</li>
              <li>Run Model → review outputs → Export Excel.</li>
            </ol>
            <div data-testid="dcf-process-note" className="mt-3 text-xs text-slate-500">
              AI can suggest ranges, but you must approve and lock inputs.
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
