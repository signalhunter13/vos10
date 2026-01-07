import React from "react";
import { NavLink } from "react-router-dom";
import { Separator } from "@/components/ui/separator";
import SystemHeader from "@/components/SystemHeader";

function NavItem({ to, label, testId }) {
  return (
    <NavLink
      data-testid={testId}
      to={to}
      className={({ isActive }) =>
        [
          "block px-4 py-2.5 text-sm rounded-lg mx-3",
          isActive
            ? "bg-slate-100 text-slate-900 font-semibold"
            : "text-slate-700 hover:bg-slate-50 hover:text-slate-900",
        ].join(" ")
      }
    >
      {label}
    </NavLink>
  );
}

export default function SideNav({ projectId, industry }) {
  const industryLabel = industry === "energy" ? "Energy & Power" : industry === "industrials" ? "Industrials" : "—";

  return (
    <div data-testid="side-nav" className="pb-6">
      <SystemHeader industryLabel={industryLabel} />

      <div className="mt-5 px-6">
        <div className="text-xs uppercase tracking-wide text-slate-500">
          Valuation Workflow
        </div>
        <div
          data-testid="side-nav-title"
          className="mt-1 text-lg font-semibold text-slate-900"
        >
          Project Workspace
        </div>
      </div>

      <Separator className="my-4" />

      <div className="space-y-1">
        <NavItem
          to={`/projects/${projectId}/setup`}
          label="1. Setup"
          testId="nav-setup"
        />
        <NavItem
          to={`/projects/${projectId}/upload`}
          label="2. Upload Hub"
          testId="nav-upload"
        />
        <NavItem
          to={`/projects/${projectId}/historicals`}
          label="3. Historicals"
          testId="nav-historicals"
        />
      </div>

      <Separator className="my-4" />

      <div className="px-6 text-xs uppercase tracking-wide text-slate-500">
        Modes
      </div>
      <div className="mt-2 space-y-1">
        <NavItem
          to={`/projects/${projectId}/dcf`}
          label="DCF (FCFF)"
          testId="nav-dcf"
        />
        <NavItem
          to={`/projects/${projectId}/comps`}
          label="Trading Comps"
          testId="nav-comps"
        />
        <NavItem
          to={`/projects/${projectId}/multiples`}
          label="Equity Multiples"
          testId="nav-multiples"
        />
      </div>

      <Separator className="my-4" />

      <div className="space-y-1">
        <NavItem
          to={`/projects/${projectId}/summary`}
          label="Valuation Summary"
          testId="nav-summary"
        />
      </div>

      <div className="mt-6 px-6">
        <div
          data-testid="design-note"
          className="text-xs leading-relaxed text-slate-500"
        >
          This interface behaves like a junior analyst: it proposes, you approve.
          Models cannot run until required assumptions are locked.
        </div>
      </div>
    </div>
  );
}
