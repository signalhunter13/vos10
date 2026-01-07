/* eslint-disable react-hooks/set-state-in-effect */

import React, { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

export default function ProjectSetup() {
  const { projectId } = useParams();
  const navigate = useNavigate();

  const { data: project, isLoading, refetch } = useQuery({
    queryKey: ["project", projectId],
    queryFn: async () => {
      const res = await api.get(`/projects/${projectId}`);
      return res.data;
    },
  });

  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("industrials");

  useEffect(() => {
    if (project) {
      setName(project.name);
      setIndustry(project.industry);
    }
  }, [project]);

  const updateMutation = useMutation({
    mutationFn: async () => {
      const res = await api.put(`/projects/${projectId}`, {
        name,
        industry,
      });
      return res.data;
    },
    onSuccess: async () => {
      await refetch();
    },
  });

  return (
    <div data-testid="project-setup" className="max-w-4xl">
      <div className="flex items-end justify-between gap-6">
        <div>
          <h1
            data-testid="project-setup-title"
            className="text-2xl font-semibold text-slate-900"
          >
            Setup
          </h1>
          <p
            data-testid="project-setup-subtitle"
            className="mt-2 text-base text-slate-600"
          >
            Industry selection conditions templates and validation logic. You can change it anytime.
          </p>
        </div>
        <Button
          data-testid="project-setup-next-button"
          className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
          onClick={() => navigate(`/projects/${projectId}/upload`)}
        >
          Next: Upload Hub
        </Button>
      </div>

      <div className="mt-6">
        <Card data-testid="project-setup-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="project-setup-card-title">Project Details</CardTitle>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <div data-testid="project-setup-loading" className="text-sm text-slate-600">
                Loading…
              </div>
            ) : (
              <div className="space-y-4">
                <div>
                  <div className="text-sm font-medium text-slate-700">Name</div>
                  <Input
                    data-testid="project-setup-name-input"
                    className="mt-2"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>

                <div>
                  <div className="text-sm font-medium text-slate-700">Industry</div>
                  <Select value={industry} onValueChange={setIndustry}>
                    <SelectTrigger
                      data-testid="project-setup-industry-trigger"
                      className="mt-2"
                    >
                      <SelectValue placeholder="Select industry" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem
                        data-testid="project-setup-industry-industrials"
                        value="industrials"
                      >
                        Industrials
                      </SelectItem>
                      <SelectItem
                        data-testid="project-setup-industry-energy"
                        value="energy"
                      >
                        Energy & Power
                      </SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    data-testid="project-setup-save-button"
                    className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
                    onClick={() => updateMutation.mutate()}
                    disabled={updateMutation.isPending}
                  >
                    Save
                  </Button>

                  <Button
                    data-testid="project-setup-refresh-button"
                    variant="secondary"
                    className="rounded-full"
                    onClick={() => refetch()}
                  >
                    Refresh
                  </Button>
                </div>

                <Alert data-testid="project-setup-warning" className="border-amber-200 bg-amber-50">
                  <AlertTitle>Industry Re-Conditioning</AlertTitle>
                  <AlertDescription>
                    Changing industry resets the default assumption templates and clears prior runs.
                    Your uploaded documents remain.
                  </AlertDescription>
                </Alert>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
