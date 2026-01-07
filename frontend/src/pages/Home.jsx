import React, { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";

export default function Home() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("industrials");

  const { data: projects, isLoading } = useQuery({
    queryKey: ["projects"],
    queryFn: async () => {
      const res = await api.get("/projects");
      return res.data;
    },
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post("/projects", { name, industry });
      return res.data;
    },
    onSuccess: (p) => {
      navigate(`/projects/${p.id}/setup`);
    },
  });

  const sorted = useMemo(() => projects || [], [projects]);

  return (
    <div data-testid="home" className="min-h-screen px-10 py-10">
      <div className="max-w-6xl">
        <div className="flex items-end justify-between gap-6">
          <div>
            <h1
              data-testid="home-title"
              className="text-4xl sm:text-5xl lg:text-6xl font-semibold tracking-tight text-slate-900"
            >
              Valuation Workspace
            </h1>
            <p
              data-testid="home-subtitle"
              className="mt-3 text-base md:text-lg text-slate-600 max-w-3xl"
            >
              Human-in-the-loop equity valuation. Upload once, control every assumption, export recruiter-safe Excel.
            </p>
          </div>
          <div
            data-testid="home-accent"
            className="hidden md:block text-sm text-[#1E3A8A] font-semibold"
          >
            Analyst-grade • Excel-first • Auditable
          </div>
        </div>

        <div className="mt-8 grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card data-testid="create-project-card" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="create-project-title">Create Project</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                <div>
                  <div className="text-sm font-medium text-slate-700">
                    Project Name
                  </div>
                  <Input
                    data-testid="project-name-input"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g., ACME Industrial Co."
                    className="mt-2"
                  />
                </div>

                <div>
                  <div className="text-sm font-medium text-slate-700">Industry</div>
                  <Select
                    value={industry}
                    onValueChange={setIndustry}
                  >
                    <SelectTrigger data-testid="industry-select-trigger" className="mt-2">
                      <SelectValue placeholder="Select industry" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem data-testid="industry-select-industrials" value="industrials">
                        Industrials
                      </SelectItem>
                      <SelectItem data-testid="industry-select-energy" value="energy">
                        Energy & Power
                      </SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <Button
                  data-testid="create-project-button"
                  className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
                  onClick={() => createMutation.mutate()}
                  disabled={!name.trim() || createMutation.isPending}
                >
                  Create & Open
                </Button>

                <div
                  data-testid="home-disclaimer"
                  className="text-xs text-slate-500 leading-relaxed"
                >
                  No auto-conclusions. No hidden assumptions. Models run only after you lock required inputs.
                </div>
              </div>
            </CardContent>
          </Card>

          <Card data-testid="projects-list-card" className="e1-card rounded-2xl">
            <CardHeader>
              <CardTitle data-testid="projects-list-title">Recent Projects</CardTitle>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <div data-testid="projects-loading" className="text-sm text-slate-600">
                  Loading…
                </div>
              ) : sorted?.length ? (
                <div className="space-y-2">
                  {sorted.map((p) => (
                    <button
                      key={p.id}
                      data-testid={`project-row-${p.id}`}
                      className="w-full text-left rounded-xl border border-slate-200 bg-white px-4 py-3 hover:bg-slate-50"
                      onClick={() => navigate(`/projects/${p.id}/setup`)}
                    >
                      <div className="flex items-center justify-between gap-4">
                        <div className="min-w-0">
                          <div
                            data-testid={`project-name-${p.id}`}
                            className="font-semibold text-slate-900 truncate"
                          >
                            {p.name}
                          </div>
                          <div
                            data-testid={`project-industry-${p.id}`}
                            className="text-xs text-slate-600 mt-0.5"
                          >
                            Industry: {p.industry}
                          </div>
                        </div>
                        <div data-testid={`project-open-${p.id}`} className="text-xs text-slate-500 shrink-0 pointer-events-none">
                          Open
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              ) : (
                <div data-testid="projects-empty" className="text-sm text-slate-600">
                  No projects yet.
                </div>
              )}

              <Separator className="my-5" />
              <div data-testid="home-note" className="text-xs text-slate-500">
                Tip: Start with Historicals, then lock assumptions panel-by-panel.
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
