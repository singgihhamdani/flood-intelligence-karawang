import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export interface PageHeaderProps {
  title: string;
  description?: string;
  badges?: ReactNode;
  actions?: ReactNode;
  bordered?: boolean;
  className?: string;
}

export function PageHeader({
  title,
  description,
  badges,
  actions,
  bordered = false,
  className,
}: PageHeaderProps) {
  return (
    <header
      className={cn(
        "flex flex-wrap items-end justify-between gap-4",
        bordered ? "border-b border-border/80 pb-4" : "pb-0.5",
        className,
      )}
    >
      <div className="space-y-1">
        {badges && <div className="flex flex-wrap items-center gap-2">{badges}</div>}
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
        {description && (
          <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">{description}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}
