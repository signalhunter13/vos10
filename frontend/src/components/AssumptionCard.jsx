import React from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

function triStatusBadge({ locked, requiredMissing, confidence }) {
  if (locked) {
    return (
      <Badge
        data-testid="assumption-status-locked"
        className="bg-emerald-50 text-emerald-700 border border-emerald-200"
      >
        🟢 Locked
      </Badge>
    );
  }

  if (requiredMissing) {
    return (
      <Badge
        data-testid="assumption-status-missing"
        className="bg-rose-50 text-rose-700 border border-rose-200"
      >
        🔴 Missing
      </Badge>
    );
  }

  const lowConfidence = confidence != null && Number(confidence) < 0.4;
  return (
    <Badge
      data-testid="assumption-status-needs-review"
      className={
        lowConfidence
          ? "bg-amber-50 text-amber-800 border border-amber-200"
          : "bg-slate-50 text-slate-700 border border-slate-200"
      }
    >
      🟡 Needs review
    </Badge>
  );
}

export default function AssumptionCard({
  card,
  requiredMissing,
  onChangeValue,
  onToggleLock,
  onApplySuggestion,
}) {
  const suggestedRange =
    card?.suggested_min != null || card?.suggested_max != null
      ? `${card?.suggested_min ?? ""} – ${card?.suggested_max ?? ""}`
      : "";

  const confidencePct =
    card?.confidence != null ? Math.round(card.confidence * 100) : null;

  const sourceLine = card?.source || "Analyst input";
  const overrideLine = card?.override_by ? `Override: ${card.override_by}` : null;

  return (
    <div
      data-testid={`assumption-card-${card.key}`}
      className="e1-card rounded-xl p-3.5"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div
            data-testid={`assumption-label-${card.key}`}
            className="text-sm font-semibold text-slate-900"
          >
            {card.label}
          </div>
          <div
            data-testid={`assumption-meta-${card.key}`}
            className="mt-1 text-xs text-slate-500"
          >
            {card.unit ? <span>{card.unit}</span> : <span>—</span>}
            {card.source ? <span className="ml-2">• {card.source}</span> : null}
            {confidencePct != null ? (
              <span className="ml-2">• Confidence: {confidencePct}%</span>
            ) : null}
          </div>
        </div>
        <div className="shrink-0">{statusBadge(card.locked)}</div>
      </div>

      <div className="mt-3 flex items-center gap-2">
        <Input
          data-testid={`assumption-value-input-${card.key}`}
          value={card.value ?? ""}
          onChange={(e) => onChangeValue(e.target.value)}
          disabled={card.locked}
          className="h-9"
        />
        <div className="flex items-center gap-2 shrink-0">
          <Switch
            data-testid={`assumption-lock-toggle-${card.key}`}
            checked={!!card.locked}
            onCheckedChange={(v) => onToggleLock(!!v)}
          />
          <div
            data-testid={`assumption-lock-text-${card.key}`}
            className="text-xs text-slate-600"
          >
            Lock
          </div>
        </div>
      </div>

      {(suggestedRange || card?.suggested_value != null) && (
        <div className="mt-3 flex items-center justify-between gap-3">
          <div
            data-testid={`assumption-suggested-range-${card.key}`}
            className="text-xs text-slate-600"
          >
            AI range: <span className="font-medium">{suggestedRange}</span>
            {card?.suggested_value != null ? (
              <span className="ml-2">(suggested: {card.suggested_value})</span>
            ) : null}
          </div>
          <Button
            data-testid={`assumption-apply-suggestion-${card.key}`}
            variant="secondary"
            className="h-8 rounded-full"
            onClick={onApplySuggestion}
            disabled={card.locked || card?.suggested_value == null}
          >
            Apply
          </Button>
        </div>
      )}
    </div>
  );
}
