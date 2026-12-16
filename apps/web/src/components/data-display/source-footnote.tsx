import { Info } from "lucide-react";

import { cn } from "@/lib/utils";

export interface SourceFootnoteProps {
  source: string;
  period?: string;
  resolution?: string;
  limitations?: string;
  className?: string;
}

export function SourceFootnote({
  source,
  period,
  resolution,
  limitations,
  className,
}: SourceFootnoteProps) {
  return (
    <aside
      className={cn(
        "flex items-start gap-2 rounded-md border border-border bg-surface px-3 py-2 text-xs text-muted-foreground",
        className,
      )}
    >
      <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
      <div className="space-y-0.5">
        <p>
          <strong className="text-foreground">Sumber:</strong> {source}
          {period ? ` · Periode: ${period}` : ""}
          {resolution ? ` · Resolusi: ${resolution}` : ""}
        </p>
        {limitations && <p className="text-[11px]">{limitations}</p>}
      </div>
    </aside>
  );
}
