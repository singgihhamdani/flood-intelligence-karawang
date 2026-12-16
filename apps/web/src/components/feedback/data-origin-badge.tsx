import { Badge } from "@/components/ui/badge";
import {
  getDataOriginDescriptor,
  PROTOTYPE_SOURCE_DESCRIPTOR,
  type DataOrigin,
} from "@/lib/status/registry";
import { cn } from "@/lib/utils";

export interface DataOriginBadgeProps {
  origin: DataOrigin;
  prototypeSource?: boolean;
  className?: string;
}

/**
 * Displays data provenance classification (ADR-010) and optional "Non-resmi (prototype)"
 * warning badge (ADR-035).
 */
export function DataOriginBadge({
  origin,
  prototypeSource = false,
  className,
}: DataOriginBadgeProps) {
  const originMeta = getDataOriginDescriptor(origin);
  const OriginIcon = originMeta.icon;
  const ProtoIcon = PROTOTYPE_SOURCE_DESCRIPTOR.icon;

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
