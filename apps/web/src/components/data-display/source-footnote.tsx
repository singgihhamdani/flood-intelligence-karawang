import { Info } from "lucide-react";

import { cn } from "@/lib/utils";

export interface SourceFootnoteProps {
  source: string;
  period?: string;
  resolution?: string;
  limitations?: string;
  variant?: "default" | "quiet";
  className?: string;
}

export function SourceFootnote({
  source,
  period,
  resolution,
  limitations,
  variant = "default",
  className,
}: SourceFootnoteProps) {
  return (
    <aside
      className={cn(
        "flex items-start gap-2 text-xs text-muted-foreground",
        variant === "default"
          ? "rounded-xl border border-border/75 bg-background/80 px-3.5 py-2.5"
          : "px-1 py-0.5",
        className,
      )}
    >
      <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary/75" aria-hidden="true" />
      <div className="space-y-0.5 leading-relaxed">
        <p>
          <strong className="font-medium text-foreground">Sumber:</strong> {source}
          {period ? ` · ${period}` : ""}
          {resolution ? ` · Resolusi: ${resolution}` : ""}
        </p>
        {limitations && <p className="text-[11px] text-muted-foreground/90">{limitations}</p>}
      </div>
    </aside>
  );
}
