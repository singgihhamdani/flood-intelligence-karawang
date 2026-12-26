import { Badge } from "@/components/ui/badge";
import {
  getDataOriginDescriptor,
  PROTOTYPE_SOURCE_DESCRIPTOR,
  type DataOrigin,
  type StatusTone,
} from "@/lib/status/registry";
import { cn } from "@/lib/utils";

export interface DataOriginBadgeProps {
  origin: DataOrigin;
  prototypeSource?: boolean;
  /**
   * "badge": bordered pill badges (default, ideal for detail panels & catalogs).
   * "quiet": calm inline icon + text metadata (reduces badge fatigue on KPI cards & summaries).
   */
  variant?: "badge" | "quiet";
  className?: string;
}

const QUIET_ICON_TONE: Record<StatusTone, string> = {
  default: "text-primary",
  secondary: "text-muted-foreground",
  outline: "text-muted-foreground",
  success: "text-success",
  warning: "text-amber-600",
  danger: "text-danger",
};

/**
 * Displays data provenance classification (ADR-010) and optional "Non-resmi (prototype)"
 * warning label (ADR-035). Always renders icon + text (never color alone).
 */
export function DataOriginBadge({
  origin,
  prototypeSource = false,
  variant = "badge",
  className,
}: DataOriginBadgeProps) {
  const originMeta = getDataOriginDescriptor(origin);
  const OriginIcon = originMeta.icon;
  const ProtoIcon = PROTOTYPE_SOURCE_DESCRIPTOR.icon;

  // Keep synthetic DEMO DATA visually unmistakable per ADR-010 even in quiet mode.
  if (variant === "quiet" && origin !== "demo") {
    return (
      <span
        className={cn(
          "inline-flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] leading-snug text-muted-foreground",
          className,
        )}
      >
        <span
          className="inline-flex items-center gap-1 whitespace-nowrap font-medium text-foreground/75"
          title={originMeta.description}
        >
          <OriginIcon
            className={cn("h-3 w-3 shrink-0", QUIET_ICON_TONE[originMeta.tone])}
            aria-hidden="true"
          />
          <span>{originMeta.label}</span>
        </span>
        {prototypeSource && (
          <span
            className="inline-flex items-center gap-1 whitespace-nowrap text-amber-700/90"
            title={PROTOTYPE_SOURCE_DESCRIPTOR.description}
          >
            <ProtoIcon className="h-2.5 w-2.5 shrink-0 text-amber-600" aria-hidden="true" />
            <span>{PROTOTYPE_SOURCE_DESCRIPTOR.label}</span>
          </span>
        )}
      </span>
    );
  }

  return (
    <span className={cn("inline-flex flex-wrap items-center gap-1.5", className)}>
      <Badge variant={originMeta.tone} title={originMeta.description}>
        <OriginIcon className="h-3 w-3 shrink-0" aria-hidden="true" />
        <span>{originMeta.label}</span>
      </Badge>
      {prototypeSource && origin !== "demo" && (
        <Badge
          variant={PROTOTYPE_SOURCE_DESCRIPTOR.tone}
          title={PROTOTYPE_SOURCE_DESCRIPTOR.description}
        >
          <ProtoIcon className="h-3 w-3 shrink-0" aria-hidden="true" />
          <span>{PROTOTYPE_SOURCE_DESCRIPTOR.label}</span>
        </Badge>
      )}
    </span>
  );
}
