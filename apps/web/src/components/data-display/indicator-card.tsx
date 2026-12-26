"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { ArrowUpRight, Clock, Info } from "lucide-react";

import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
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
  href?: string;
  actionLabel?: string;
  className?: string;
}

/**
 * Data-truthful KPI card (ARCHITECTURE §5.4).
 * Uses a fixed-slot 3-row layout for aligned baseline scanning and progressive disclosure
 * (full source/period/timestamp inside the info popover) to prevent truncation & badge fatigue.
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
  href,
  actionLabel,
  className,
}: IndicatorCardProps) {
  const isUnavailable = status === "unavailable" || value === null || Number.isNaN(value);
  const isStale = status === "stale" && !isUnavailable;
  const [infoOpen, setInfoOpen] = useState(false);
  const popoverId = useId();
  const infoWrapperRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!infoOpen) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setInfoOpen(false);
      }
    };
    const onPointerDown = (event: PointerEvent) => {
      if (infoWrapperRef.current && !infoWrapperRef.current.contains(event.target as Node)) {
        setInfoOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pointerdown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, [infoOpen]);

  const hasDetails = Boolean(period || source || updatedAt);

  return (
    <div
      className={cn(
        "group relative flex flex-col justify-between rounded-xl border p-4 transition-all duration-150",
        isUnavailable
          ? "border-dashed border-border bg-card/70"
          : "border-border/80 bg-card shadow-[0_1px_2px_rgba(15,23,42,0.03)]",
        href &&
          "hover:border-primary/40 hover:bg-card hover:shadow-[0_4px_14px_rgba(15,23,42,0.06)]",
        infoOpen && "z-30",
        "has-[.group\\/info:hover]:z-30 has-[.group\\/info:focus-within]:z-30",
        className,
      )}
    >
      {href && (
        <Link
          href={href}
          aria-label={actionLabel ? `${label} — ${actionLabel}` : `Buka detail ${label}`}
          className="absolute inset-0 z-0 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"
        />
      )}

      {/* Slot 1: Fixed-height header for aligned numeric baselines across the row */}
      <div className="flex min-h-[34px] items-start justify-between gap-2">
        <h2 className="pointer-events-none relative z-10 line-clamp-2 text-xs font-medium leading-[1.35] text-muted-foreground">
          {label}
        </h2>

        <div className="relative z-20 flex shrink-0 items-center gap-1" ref={infoWrapperRef}>
          {isStale && (
            <span
              className="pointer-events-none inline-flex items-center gap-1 rounded-md bg-warning/10 px-1.5 py-0.5 text-[10px] font-medium text-warning"
              title="Data melewati interval pembaruan yang diharapkan."
            >
              <Clock className="h-2.5 w-2.5" aria-hidden="true" />
              Perlu pembaruan
            </span>
          )}

          {hasDetails && (
            <div className="group/info relative">
              <button
                type="button"
                aria-label={`Detail sumber dan pembaruan ${label}`}
                aria-expanded={infoOpen}
                aria-describedby={popoverId}
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  setInfoOpen((prev) => !prev);
                }}
                className="flex h-6 w-6 -mr-1 -mt-0.5 items-center justify-center rounded-md text-muted-foreground/60 transition-colors hover:bg-surface hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"
              >
                <Info className="h-3.5 w-3.5" aria-hidden="true" />
              </button>

              <div
                id={popoverId}
                role="tooltip"
                className={cn(
                  "absolute right-0 top-7 z-30 w-64 max-w-[calc(100vw-3rem)] rounded-lg border border-border bg-popover p-3 text-[11px] text-popover-foreground shadow-lg transition-all duration-150",
                  infoOpen
                    ? "visible translate-y-0 opacity-100 pointer-events-auto"
                    : "invisible -translate-y-1 opacity-0 pointer-events-none group-hover/info:visible group-hover/info:translate-y-0 group-hover/info:opacity-100 group-focus-within/info:visible group-focus-within/info:translate-y-0 group-focus-within/info:opacity-100",
                )}
              >
                <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Metadata Indikator
                </div>
                <dl className="space-y-2 leading-snug">
                  {period && (
                    <div>
                      <dt className="text-[10px] text-muted-foreground">Periode / Cakupan</dt>
                      <dd className="mt-0.5 font-medium text-foreground tabular-nums">{period}</dd>
                    </div>
                  )}
                  {source && (
                    <div>
                      <dt className="text-[10px] text-muted-foreground">Sumber</dt>
                      <dd className="mt-0.5 font-medium text-foreground">{source}</dd>
                    </div>
                  )}
                  <div>
                    <dt className="text-[10px] text-muted-foreground">Pembaruan</dt>
                    <dd className="mt-0.5 text-foreground tabular-nums">
                      {formatWibDateTime(updatedAt)}
                    </dd>
                  </div>
                </dl>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Slot 2: Primary metric (or honest unavailable placeholder) */}
      <div className="pointer-events-none relative z-10 mt-3 flex-1">
        {isUnavailable ? (
          <div className="space-y-1">
            <div className="flex items-baseline gap-2">
              <span
                className="text-[28px] font-semibold leading-none tracking-tight text-muted-foreground/45"
                aria-hidden="true"
              >
                —
              </span>
              <span className="text-xs font-medium text-muted-foreground">Data belum tersedia</span>
            </div>
            <p
              className="line-clamp-2 pt-0.5 text-[11px] leading-relaxed text-muted-foreground"
              title={unavailableReason ?? undefined}
            >
              {unavailableReason ?? "Dataset sumber belum tersedia di database."}
            </p>
          </div>
        ) : (
          <div className="space-y-1">
            <div className="flex items-baseline gap-1.5">
              <span className="text-[28px] font-semibold leading-none tracking-tight text-foreground tabular-nums">
                {formatNumberId(value)}
              </span>
              {unit && <span className="text-xs font-medium text-muted-foreground">{unit}</span>}
            </div>
            {period && (
              <p
                className="truncate pt-0.5 text-[11px] text-muted-foreground tabular-nums"
                title={period}
              >
                {period.replace(/\s*\(ST_Union\)\s*$/i, "")}
              </p>
            )}
          </div>
        )}
      </div>

      {/* Slot 3: Quiet provenance footer or contextual micro-action (aligned divider height) */}
      <div className="pointer-events-none relative z-10 mt-3.5 flex min-h-[36px] items-center justify-between gap-2 border-t border-border/60 pt-2.5">
        {isUnavailable ? (
          <span
            className={cn(
              "inline-flex items-center gap-1 text-[11px] font-medium",
              href && actionLabel ? "text-primary" : "text-muted-foreground",
            )}
          >
            {href && actionLabel ? actionLabel : "Menunggu impor data"}
          </span>
        ) : dataOrigin ? (
          <DataOriginBadge
            origin={dataOrigin}
            prototypeSource={prototypeSource}
            variant="quiet"
            className="flex-col items-start gap-0.5"
          />
        ) : (
          <span className="text-[11px] text-muted-foreground">Terverifikasi sistem</span>
        )}

        {href && (
          <ArrowUpRight
            className={cn(
              "h-3.5 w-3.5 shrink-0 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:-translate-y-0.5",
              isUnavailable
                ? "text-primary/80 group-hover:text-primary"
                : "text-muted-foreground/45 group-hover:text-primary",
            )}
            aria-hidden="true"
          />
        )}
      </div>
    </div>
  );
}
