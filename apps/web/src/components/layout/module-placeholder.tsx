import Link from "next/link";
import { Map } from "lucide-react";

import { SourceFootnote } from "@/components/data-display/source-footnote";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export interface ModulePlaceholderProps {
  title: string;
  description: string;
  phaseLabel: string;
  tier: "prototype" | "mvp" | "phase5";
  requiredData: string;
  explanation: string;
  limitations?: string;
}

export function ModulePlaceholder({
  title,
  description,
  phaseLabel,
  tier,
  requiredData,
  explanation,
  limitations,
}: ModulePlaceholderProps) {
  return (
    <div className="mx-auto max-w-5xl space-y-5 p-4 md:p-6">
      <PageHeader
        title={title}
        description={description}
        badges={
          <>
            <Badge variant={tier === "prototype" ? "default" : "secondary"}>{phaseLabel}</Badge>
            <StatusBadge
              status="unavailable"
              labelOverride={tier === "prototype" ? "Data belum tersedia" : "Coming later"}
            />
          </>
        }
        actions={
          <Button asChild variant="outline" size="sm">
            <Link href="/map">
              <Map className="h-3.5 w-3.5" aria-hidden="true" />
              Kembali ke Map Explorer
            </Link>
          </Button>
        }
      />

      <DataStateBoundary
        state="unavailable"
        title={
          tier === "prototype"
            ? `${title} — Data belum tersedia`
            : `${title} — Dijadwalkan pada ${phaseLabel}`
        }
        description={explanation}
        requiredData={requiredData}
      />

      {limitations && (
        <SourceFootnote source="Ketentuan PRD v1.1 & PROTOTYPE_PLAN.md" limitations={limitations} />
      )}
    </div>
  );
}
