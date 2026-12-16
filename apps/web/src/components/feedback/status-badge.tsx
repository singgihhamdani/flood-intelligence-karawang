import { Badge } from "@/components/ui/badge";
import { getStatusDescriptor, type StatusDomain } from "@/lib/status/registry";
import { cn } from "@/lib/utils";

export interface StatusBadgeProps {
  status: string;
  domain?: StatusDomain;
  labelOverride?: string;
  className?: string;
}

/**
 * Always renders an icon + text label (never color alone — PRD §6.4, ARCHITECTURE §5.4).
 */
export function StatusBadge({ status, domain, labelOverride, className }: StatusBadgeProps) {
  const descriptor = getStatusDescriptor(status, domain);
  const Icon = descriptor.icon;
  const isSpinning = status === "processing" || status === "running";

  return (
    <Badge variant={descriptor.tone} className={cn("whitespace-nowrap", className)}>
      <Icon className={cn("h-3 w-3 shrink-0", isSpinning && "animate-spin")} aria-hidden="true" />
      <span>{labelOverride ?? descriptor.label}</span>
    </Badge>
  );
}
