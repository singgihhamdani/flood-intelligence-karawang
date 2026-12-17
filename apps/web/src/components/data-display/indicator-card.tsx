import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatNumberId, formatWibDateTime } from "@/lib/format";
import type { DataOrigin } from "@/lib/status/registry";
import { cn } from "@/lib/utils";

export interface IndicatorCardProps {
  label: string;
  status: "available" | "stale" | "unavailable";
  value: number | null;
  unit?: string | null;
  period?: string | null;
  source?: string | null;
  dataOrigin?: DataOrigin | null;
  prototypeSource?: boolean;
  updatedAt?: string | null;
  unavailableReason?: string | null;
  className?: string;
}

/**
 * Data-truthful KPI card (ARCHITECTURE §5.4).
 * Strict invariant: when status === "unavailable" or value is null, NEVER renders a numeric value.
 */
export function IndicatorCard({
  label,
  status,
  value,
  unit,
  period,
  source,
  dataOrigin,
  prototypeSource = false,
  updatedAt,
  unavailableReason,
  className,
}: IndicatorCardProps) {
  const isUnavailable = status === "unavailable" || value === null || Number.isNaN(value);

  return (
    <Card className={cn("flex flex-col justify-between", className)}>
      <CardHeader className="space-y-2 pb-2">
        <div className="flex flex-wrap items-start justify-between gap-1.5">
          <CardTitle className="min-w-[88px] flex-1 text-xs font-medium leading-snug text-muted-foreground">
            {label}
          </CardTitle>
          <StatusBadge status={isUnavailable ? "unavailable" : status} className="shrink-0" />
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {isUnavailable ? (
          <div className="space-y-1.5">
            <p className="text-sm font-semibold text-foreground">Data belum tersedia</p>
            <p className="text-xs leading-relaxed text-muted-foreground">
              {unavailableReason ?? "Dataset sumber belum tersedia di database."}
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            <div className="flex items-baseline gap-1.5">
              <span className="text-2xl font-semibold tracking-tight text-foreground tabular-nums">
                {formatNumberId(value)}
              </span>
              {unit && <span className="text-xs font-medium text-muted-foreground">{unit}</span>}
            </div>
            {dataOrigin && (
              <DataOriginBadge origin={dataOrigin} prototypeSource={prototypeSource} />
            )}
          </div>
        )}

        <dl className="space-y-0.5 border-t border-border pt-2.5 text-[11px] text-muted-foreground">
          {period && (
            <div className="flex justify-between gap-2">
              <dt>Periode</dt>
              <dd className="truncate font-medium text-foreground tabular-nums">{period}</dd>
            </div>
          )}
          {source && (
            <div className="flex justify-between gap-2">
              <dt>Sumber</dt>
              <dd className="truncate font-medium text-foreground">{source}</dd>
            </div>
          )}
          <div className="flex justify-between gap-2">
            <dt>Pembaruan</dt>
            <dd className="tabular-nums">{formatWibDateTime(updatedAt)}</dd>
          </div>
        </dl>
      </CardContent>
    </Card>
  );
}
