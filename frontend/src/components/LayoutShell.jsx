import React from "react";
import { Outlet, useLocation, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import SideNav from "@/components/SideNav";
import AssumptionsPanel from "@/components/AssumptionsPanel";
import { api } from "@/lib/api";

export default function LayoutShell() {
  const { projectId } = useParams();
  const location = useLocation();

  const { data: project } = useQuery({
    queryKey: ["project", projectId],
    queryFn: async () => {
      const res = await api.get(`/projects/${projectId}`);
      return res.data;
    },
  });

  const mode = (() => {
    if (location.pathname.endsWith("/dcf")) return "dcf";
    if (location.pathname.endsWith("/comps")) return "comps";
    if (location.pathname.endsWith("/multiples")) return "multiples";
    // summary, upload, setup, historicals still show assumptions panel in "dcf" context by default
    return "dcf";
  })();

  return (
    <div
      data-testid="layout-shell"
      className="min-h-screen grid grid-cols-[260px_1fr_420px]"
    >
      <aside
        data-testid="left-sidenav"
        className="border-r border-slate-200/80 bg-white/70 backdrop-blur-sm"
      >
        <SideNav projectId={projectId} industry={project?.industry} />
      </aside>

      <main data-testid="main-workspace" className="px-8 py-7">
        <Outlet />
      </main>

      <aside
        data-testid="assumptions-panel-container"
        className="border-l border-slate-200/80 bg-white/70 backdrop-blur-sm"
      >
        <AssumptionsPanel projectId={projectId} mode={mode} />
      </aside>
    </div>
  );
}
