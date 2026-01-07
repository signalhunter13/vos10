/* eslint-disable react-hooks/set-state-in-effect */

import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, downloadUrl } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

function coerceNum(v) {
  if (v === "") return null;
  const n = Number(v);
  if (Number.isNaN(n)) return null;
  return n;
}

function requiredStatsFromGating(gating) {
  const req = gating?.required;
  const total = req?.required_total ?? 0;
  const locked = req?.required_locked ?? 0;
  const pending = Math.max(0, total - locked);
  return { total, locked, pending, complete: req?.required_complete === true };
}

export default function ModeComps() {
  const { projectId } = useParams();

  const scenario = "base";

  const { data: peersDoc, isLoading, refetch } = useQuery({
    queryKey: ["comps-peers", projectId],
    queryFn: async () => {
      const res = await api.get(`/projects/${projectId}/comps/peers`);
      return res.data;
    },
  });

  const { data: run, refetch: refetchRun } = useQuery({
    queryKey: ["latest-run", projectId, "comps", scenario],
    queryFn: async () => {
      const res = await api.get(
        `/projects/${projectId}/modes/comps/latest-run?scenario=${scenario}`,
      );
      return res.data;
    },
  });

  const { data: gating, refetch: refetchGating } = useQuery({
    queryKey: ["gating", projectId, "comps", scenario],
    queryFn: async () => {
      const res = await api.get(
        `/projects/${projectId}/modes/comps/gating?scenario=${scenario}`,
      );
      return res.data;
    },
  });

  const [draft, setDraft] = useState(null);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    if (peersDoc) {
      setDraft(peersDoc);
      setDirty(false);
    }
  }, [peersDoc]);

  const savePeersMutation = useMutation({
    mutationFn: async () => {
      const res = await api.put(`/projects/${projectId}/comps/peers`, draft);
      return res.data;
    },
    onSuccess: async () => {
      await refetch();
    },
  });

  const runMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post(
        `/projects/${projectId}/modes/comps/run?scenario=${scenario}`,
      );
      return res.data;
    },
    onSuccess: async () => {
      await refetchRun();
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
    () => downloadUrl(`/projects/${projectId}/modes/comps/export.xlsx?scenario=${scenario}`),
    [projectId],
  );

  const addRow = () => {
    setDraft((prev) => {
      const next = structuredClone(prev);
      next.peers.push({
        key: crypto.randomUUID(),
        name: "",
        ev: null,
        ebitda: null,
        net_income: null,
        shares: null,
      });
      return next;
    });
    setDirty(true);
  };

  const removeRow = (key) => {
    setDraft((prev) => {
      const next = structuredClone(prev);
      next.peers = next.peers.filter((p) => p.key !== key);
      return next;
    });
    setDirty(true);
  };

  const setCell = (key, field, value) => {
    setDraft((prev) => {
      const next = structuredClone(prev);
      const idx = next.peers.findIndex((p) => p.key === key);
      if (idx >= 0) next.peers[idx][field] = value;
      return next;
    });
    setDirty(true);
  };

  return (
    <div data-testid="mode-comps" className="max-w-6xl">
      <div className="flex items-end justify-between gap-6">
        <div>
          <h1 data-testid="comps-title" className="text-2xl font-semibold text-slate-900">
            Trading Comparables
          </h1>
          <p data-testid="comps-subtitle" className="mt-2 text-base text-slate-600">
            Maintain a peer table, lock comps assumptions (right panel), then run and export.
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          {!req.complete && (
            <div
              data-testid="comps-gating-banner"
              className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-slate-800"
            >
              🔒 Model locked: {req.pending} / {req.total} required assumptions pending
            </div>
          )}

          <div className="flex items-center gap-2">
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <div
                    data-testid="comps-run-button-wrapper"
                    className="inline-flex"
                    style={{ pointerEvents: "auto" }}
                  >
                    <Button
                      data-testid="comps-run-button"
                      className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
                      onClick={() => runMutation.mutate()}
                      disabled={runMutation.isPending || runDisabled}
                    >
                      Run
                    </Button>
                  </div>
                </TooltipTrigger>
                {runDisabled && (
                  <TooltipContent data-testid="comps-run-disabled-tooltip" className="bg-slate-900 text-white">
                    Lock required assumptions to proceed
                  </TooltipContent>
                )}
              </Tooltip>
            </TooltipProvider>

            <a
              data-testid="comps-export-link"
              href={exportHref}
              className="inline-flex items-center rounded-full px-4 py-2 text-sm font-semibold bg-white border border-slate-200 text-slate-900 hover:bg-slate-50"
              onClick={async (e) => {
                e.preventDefault();
                try {
                  await api.post(`/projects/${projectId}/modes/comps/freeze?scenario=${scenario}`, {});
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

          {gating?.frozen && (
            <div
              data-testid="comps-frozen-note"
              className="text-[11px] text-slate-600"
            >
              Model exported — assumptions frozen for this version • Model Version: {gating?.model_version || "v1.0"}
            </div>
          )}
        </div>
      </div>

      {/* UI-level gating now disables Run pre-emptively. */}

      {run?.status === "success" && (
        <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-4">
          <Card data-testid="comps-output-low" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="comps-output-low-title">Low</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="comps-output-low-value" className="text-2xl font-semibold text-slate-900">
                {run?.results?.headline?.range_low?.toFixed?.(2) ?? "—"}
              </div>
            </CardContent>
          </Card>
          <Card data-testid="comps-output-mid" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="comps-output-mid-title">Median</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="comps-output-mid-value" className="text-2xl font-semibold text-slate-900">
                {run?.results?.headline?.range_mid?.toFixed?.(2) ?? "—"}
              </div>
            </CardContent>
          </Card>
          <Card data-testid="comps-output-high" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="comps-output-high-title">High</CardTitle>
            </CardHeader>
            <CardContent>
              <div data-testid="comps-output-high-value" className="text-2xl font-semibold text-slate-900">
                {run?.results?.headline?.range_high?.toFixed?.(2) ?? "—"}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <div className="mt-6">
        <Card data-testid="peers-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="peers-title">Peer Table (Manual)</CardTitle>
          </CardHeader>
          <CardContent>
            <div
              data-testid="peers-inline-note"
              className="mb-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700"
            >
              EV is entered manually to preserve analyst judgment. P/E and EV/EBITDA are computed in Excel export.
            </div>
            {isLoading || !draft ? (
              <div data-testid="peers-loading" className="text-sm text-slate-600">
                Loading…
              </div>
            ) : (
              <div className="space-y-3">
                <div className="flex items-center gap-2">
                  <Button
                    data-testid="peers-add-row"
                    variant="secondary"
                    className="rounded-full"
                    onClick={addRow}
                  >
                    Add Row
                  </Button>
                  <Button
                    data-testid="peers-save-button"
                    className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
                    onClick={() => savePeersMutation.mutate()}
                    disabled={!dirty || savePeersMutation.isPending}
                  >
                    Save Peers
                  </Button>
                </div>

                <Table data-testid="peers-table">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Peer</TableHead>
                      <TableHead>EV</TableHead>
                      <TableHead>EBITDA</TableHead>
                      <TableHead>Net Income</TableHead>
                      <TableHead>Shares</TableHead>
                      <TableHead></TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {draft.peers.map((p) => (
                      <TableRow key={p.key} data-testid={`peer-row-${p.key}`}>
                        <TableCell>
                          <Input
                            data-testid={`peer-name-${p.key}`}
                            value={p.name}
                            onChange={(e) => setCell(p.key, "name", e.target.value)}
                            className="h-8"
                          />
                        </TableCell>
                        <TableCell>
                          <Input
                            data-testid={`peer-ev-${p.key}`}
                            value={p.ev ?? ""}
                            onChange={(e) => setCell(p.key, "ev", coerceNum(e.target.value))}
                            className="h-8"
                          />
                        </TableCell>
                        <TableCell>
                          <Input
                            data-testid={`peer-ebitda-${p.key}`}
                            value={p.ebitda ?? ""}
                            onChange={(e) => setCell(p.key, "ebitda", coerceNum(e.target.value))}
                            className="h-8"
                          />
                        </TableCell>
                        <TableCell>
                          <Input
                            data-testid={`peer-ni-${p.key}`}
                            value={p.net_income ?? ""}
                            onChange={(e) =>
                              setCell(p.key, "net_income", coerceNum(e.target.value))
                            }
                            className="h-8"
                          />
                        </TableCell>
                        <TableCell>
                          <Input
                            data-testid={`peer-shares-${p.key}`}
                            value={p.shares ?? ""}
                            onChange={(e) =>
                              setCell(p.key, "shares", coerceNum(e.target.value))
                            }
                            className="h-8"
                          />
                        </TableCell>
                        <TableCell>
                          <Button
                            data-testid={`peer-remove-${p.key}`}
                            variant="secondary"
                            className="rounded-full"
                            onClick={() => removeRow(p.key)}
                          >
                            Remove
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>

                <div data-testid="peers-note" className="text-xs text-slate-500">
                  For MVP, EV is used directly. P/E and EV/EBITDA are computed in Excel export.
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
