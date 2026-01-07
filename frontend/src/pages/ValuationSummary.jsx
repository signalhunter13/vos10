/* eslint-disable react-hooks/set-state-in-effect */

import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";

function fmt(x) {
  if (x == null || Number.isNaN(Number(x))) return "—";
  return Number(x).toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export default function ValuationSummary() {
  const { projectId } = useParams();
  const { data, refetch } = useQuery({
    queryKey: ["valuation-summary", projectId],
    queryFn: async () => {
      const res = await api.get(`/projects/${projectId}/valuation-summary`);
      return res.data;
    },
  });

  const [narrative, setNarrative] = useState("");

  useEffect(() => {
    if (data?.narrative != null && data.narrative !== "") {
      setNarrative(data.narrative);
      return;
    }

    // Default editable template scaffold
    if (data && (data?.narrative == null || data.narrative === "")) {
      setNarrative(
        "DCF implies an intrinsic value range of [X–Y], driven by normalized margins and steady-state utilisation assumptions.\n" +
          "Trading comparables suggest valuation [in line / at a discount / at a premium] to peers.",
      );
    }
  }, [data]);

  const saveMutation = useMutation({
    mutationFn: async () => {
      const res = await api.put(`/projects/${projectId}/valuation-summary`, {
        narrative,
      });
      return res.data;
    },
    onSuccess: async () => {
      await refetch();
    },
  });

  const dcf = data?.dcf?.results?.headline;
  const comps = data?.comps?.results?.headline;

  const dcfDisplay = useMemo(() => {
    if (!dcf) return "—";
    return dcf.equity_value_per_share != null
      ? fmt(dcf.equity_value_per_share)
      : "—";
  }, [dcf]);

  return (
    <div data-testid="valuation-summary" className="max-w-6xl">
      <div>
        <h1
          data-testid="summary-title"
          className="text-2xl font-semibold text-slate-900"
        >
          Valuation Summary
        </h1>
        <p data-testid="summary-subtitle" className="mt-2 text-base text-slate-600">
          Combines conclusions (not calculations): DCF output + Comps multiple range + your narrative.
        </p>
      </div>

      <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card data-testid="summary-dcf-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="summary-dcf-title">DCF (Base)</CardTitle>
          </CardHeader>
          <CardContent>
            <div data-testid="summary-dcf-value" className="text-3xl font-semibold text-slate-900">
              {dcfDisplay}
            </div>
            <div data-testid="summary-dcf-note" className="text-xs text-slate-500 mt-2">
              Equity value per share (if shares provided). Run DCF to populate.
            </div>
          </CardContent>
        </Card>

        <Card data-testid="summary-comps-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="summary-comps-title">Trading Comps (Base)</CardTitle>
          </CardHeader>
          <CardContent>
            <div data-testid="summary-comps-value" className="text-3xl font-semibold text-slate-900">
              {comps ? `${fmt(comps.range_low)} – ${fmt(comps.range_high)} (${comps.primary_multiple})` : "—"}
            </div>
            <div data-testid="summary-comps-note" className="text-xs text-slate-500 mt-2">
              Range based on peers table. Run Comps to populate.
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="mt-6">
        <Card data-testid="summary-narrative-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="summary-narrative-title">Analyst Commentary</CardTitle>
          </CardHeader>
          <CardContent>
            <Textarea
              data-testid="summary-narrative-textarea"
              value={narrative}
              onChange={(e) => setNarrative(e.target.value)}
              placeholder="Write the investment case, risks, and how you triangulate DCF vs comps."
              className="min-h-[160px]"
            />
            <div className="mt-3 flex items-center gap-2">
              <Button
                data-testid="summary-save-button"
                className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
                onClick={() => saveMutation.mutate()}
                disabled={saveMutation.isPending}
              >
                Save Commentary
              </Button>
              <Button
                data-testid="summary-refresh-button"
                variant="secondary"
                className="rounded-full"
                onClick={() => refetch()}
              >
                Refresh
              </Button>
            </div>
            <div data-testid="summary-narrative-note" className="mt-3 text-xs text-slate-500">
              This view does not merge calculations—only conclusions and narrative.
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
