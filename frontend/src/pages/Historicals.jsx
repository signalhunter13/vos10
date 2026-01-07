/* eslint-disable react-hooks/set-state-in-effect */

import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

const METRICS = [
  { section: "income_statement", key: "revenue", label: "Revenue" },
  { section: "income_statement", key: "ebit", label: "EBIT" },
  { section: "income_statement", key: "da", label: "D&A" },
  { section: "balance_sheet", key: "debt", label: "Debt" },
  { section: "balance_sheet", key: "cash", label: "Cash" },
  { section: "balance_sheet", key: "shares", label: "Shares" },
  { section: "balance_sheet", key: "nwc", label: "NWC" },
];

function coerceNum(v) {
  if (v === "") return null;
  const n = Number(v);
  if (Number.isNaN(n)) return null;
  return n;
}

export default function Historicals() {
  const { projectId } = useParams();
  const [draft, setDraft] = useState(null);
  const [dirty, setDirty] = useState(false);

  const { data, isLoading, refetch } = useQuery({
    queryKey: ["historicals", projectId],
    queryFn: async () => {
      const res = await api.get(`/projects/${projectId}/historicals`);
      return res.data;
    },
  });

  useEffect(() => {
    if (data) {
      setDraft(data);
      setDirty(false);
    }
  }, [data]);

  const saveMutation = useMutation({
    mutationFn: async () => {
      const res = await api.put(`/projects/${projectId}/historicals`, draft);
      return res.data;
    },
    onSuccess: (saved) => {
      setDraft(saved);
      setDirty(false);
    },
  });

  const years = useMemo(() => draft?.years || [], [draft]);

  const setYear = (idx, value) => {
    setDraft((prev) => {
      const next = structuredClone(prev);
      next.years[idx] = Number(value);
      return next;
    });
    setDirty(true);
  };

  const setMetric = (section, key, idx, value) => {
    setDraft((prev) => {
      const next = structuredClone(prev);
      next[section][key][idx] = coerceNum(value);
      return next;
    });
    setDirty(true);
  };

  const hasLatestRevenue = useMemo(() => {
    const rev = draft?.income_statement?.revenue || [];
    return rev[rev.length - 1] != null;
  }, [draft]);

  return (
    <div data-testid="historicals" className="max-w-6xl">
      <div>
        <h1
          data-testid="historicals-title"
          className="text-2xl font-semibold text-slate-900"
        >
          Historicals
        </h1>
        <p
          data-testid="historicals-subtitle"
          className="mt-2 text-base text-slate-600"
        >
          Manual inputs shared across all modes. At minimum, enter latest-year Revenue. Debt/Cash/Shares improve per-share outputs.
        </p>
      </div>

      <div className="mt-6 flex items-center gap-2">
        <Button
          data-testid="historicals-save-button"
          className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
          onClick={() => saveMutation.mutate()}
          disabled={!dirty || saveMutation.isPending || isLoading}
        >
          Save
        </Button>
        <Button
          data-testid="historicals-refresh-button"
          variant="secondary"
          className="rounded-full"
          onClick={() => refetch()}
        >
          Refresh
        </Button>
      </div>

      {!hasLatestRevenue && (
        <div className="mt-4">
          <Alert data-testid="historicals-warning" className="border-amber-200 bg-amber-50">
            <AlertTitle>Required</AlertTitle>
            <AlertDescription>
              DCF run requires latest-year Revenue. Please enter it before running.
            </AlertDescription>
          </Alert>
        </div>
      )}

      <div className="mt-6">
        <Card data-testid="historicals-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="historicals-card-title">5-Year Table</CardTitle>
          </CardHeader>
          <CardContent>
            {isLoading || !draft ? (
              <div data-testid="historicals-loading" className="text-sm text-slate-600">
                Loading…
              </div>
            ) : (
              <Table data-testid="historicals-table">
                <TableHeader>
                  <TableRow>
                    <TableHead>Line Item</TableHead>
                    {years.map((y, idx) => (
                      <TableHead key={idx}>
                        <Input
                          data-testid={`historicals-year-${idx}`}
                          value={y}
                          onChange={(e) => setYear(idx, e.target.value)}
                          className="h-8"
                        />
                      </TableHead>
                    ))}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {METRICS.map((m) => (
                    <TableRow key={m.key} data-testid={`historicals-row-${m.key}`}>
                      <TableCell
                        data-testid={`historicals-label-${m.key}`}
                        className="font-semibold text-slate-900"
                      >
                        <div className="flex items-center gap-2">
                          <span>{m.label}</span>
                          {m.key === "revenue" ? (
                            <span
                              data-testid="historicals-required-revenue"
                              className="text-[11px] font-semibold text-rose-700 bg-rose-50 border border-rose-200 rounded-full px-2 py-0.5"
                            >
                              Required
                            </span>
                          ) : null}
                          {m.key === "debt" || m.key === "cash" || m.key === "shares" ? (
                            <span
                              data-testid={`historicals-recommended-${m.key}`}
                              className="text-[11px] font-semibold text-amber-800 bg-amber-50 border border-amber-200 rounded-full px-2 py-0.5"
                            >
                              Strongly recommended
                            </span>
                          ) : null}
                        </div>
                      </TableCell>
                      {years.map((_, idx) => (
                        <TableCell key={idx}>
                          <Input
                            data-testid={`historicals-input-${m.key}-${idx}`}
                            value={draft[m.section][m.key][idx] ?? ""}
                            onChange={(e) =>
                              setMetric(m.section, m.key, idx, e.target.value)
                            }
                            className="h-8"
                          />
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}

            <div
              data-testid="historicals-note"
              className="mt-4 text-xs text-slate-500"
            >
              Units are your choice (USD, INR, etc.) as long as consistent. Excel export will follow your inputs.
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
