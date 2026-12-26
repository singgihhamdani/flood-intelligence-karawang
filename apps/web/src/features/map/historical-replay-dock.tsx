"use client";

import { useEffect, useMemo } from "react";
import {
  CloudRain,
  Crosshair,
  History,
  Loader2,
  Pause,
  Play,
  SkipBack,
  SkipForward,
  X,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  computeCumulativeReplaySummary,
  formatReplayMonthLong,
  formatReplayMonthShort,
} from "@/features/map/replay-filters";
import { useFloodReplayTimeline } from "@/lib/api/queries";
import { useMapStore } from "@/stores/map-store";

export function HistoricalReplayDock() {
  const replayActive = useMapStore((s) => s.replayActive);
  const replayMonth = useMapStore((s) => s.replayMonth);
  const replayMode = useMapStore((s) => s.replayMode);
  const replayPlaying = useMapStore((s) => s.replayPlaying);
  const replaySpeedMs = useMapStore((s) => s.replaySpeedMs);

  const closeReplay = useMapStore((s) => s.closeReplay);
  const setReplayMonth = useMapStore((s) => s.setReplayMonth);
  const setReplayMode = useMapStore((s) => s.setReplayMode);
  const setReplayPlaying = useMapStore((s) => s.setReplayPlaying);
  const setReplaySpeedMs = useMapStore((s) => s.setReplaySpeedMs);
  const requestView = useMapStore((s) => s.requestView);

  const { data: timeline, isLoading, isError, refetch } = useFloodReplayTimeline(replayActive);
  const frames = useMemo(() => timeline?.frames ?? [], [timeline]);

  // Select first available month when opened without an explicit month.
  useEffect(() => {
    if (!replayActive || frames.length === 0) {
      return;
    }
    const exists = replayMonth ? frames.some((f) => f.month === replayMonth) : false;
    if (!exists) {
      const first = frames[0];
      if (first) {
        setReplayMonth(first.month);
      }
    }
  }, [replayActive, frames, replayMonth, setReplayMonth]);

  const activeIndex = useMemo(() => {
    if (frames.length === 0) {
      return -1;
    }
    if (!replayMonth) {
      return 0;
    }
    const idx = frames.findIndex((f) => f.month === replayMonth);
    return idx >= 0 ? idx : 0;
  }, [frames, replayMonth]);

  const activeFrame = activeIndex >= 0 ? frames[activeIndex] ?? null : null;

  const maxEventCount = useMemo(
    () => Math.max(1, ...frames.map((f) => f.event_count)),
    [frames],
  );

  const cumulativeSummary = useMemo(
    () => computeCumulativeReplaySummary(frames, activeFrame?.month ?? null),
    [frames, activeFrame],
  );

  // Playback interval timer.
  useEffect(() => {
    if (!replayActive || !replayPlaying || frames.length <= 1) {
      return;
    }
    const timer = window.setInterval(() => {
      const currentMonth = useMapStore.getState().replayMonth;
      const idx = frames.findIndex((f) => f.month === currentMonth);
      const nextIdx = idx < 0 ? 0 : idx + 1;
      if (nextIdx >= frames.length) {
        setReplayPlaying(false);
        return;
      }
      const nextFrame = frames[nextIdx];
      if (nextFrame) {
        setReplayMonth(nextFrame.month);
      }
    }, replaySpeedMs);
    return () => window.clearInterval(timer);
  }, [replayActive, replayPlaying, replaySpeedMs, frames, setReplayMonth, setReplayPlaying]);

  // Keyboard shortcuts while replay dock is open (ignore when typing in inputs).
  useEffect(() => {
    if (!replayActive || frames.length === 0) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (event.key === "ArrowRight") {
        event.preventDefault();
        setReplayPlaying(false);
        const next = frames[Math.min(frames.length - 1, Math.max(0, activeIndex) + 1)];
        if (next) setReplayMonth(next.month);
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        setReplayPlaying(false);
        const prev = frames[Math.max(0, activeIndex - 1)];
        if (prev) setReplayMonth(prev.month);
      } else if (event.key === "Escape") {
        closeReplay();
      } else if (event.key === " ") {
        event.preventDefault();
        if (!replayPlaying && activeIndex >= frames.length - 1 && frames[0]) {
          setReplayMonth(frames[0].month);
          setReplayPlaying(true);
        } else {
          setReplayPlaying(!replayPlaying);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [replayActive, frames, activeIndex, replayPlaying, closeReplay, setReplayMonth, setReplayPlaying]);

  if (!replayActive) {
    return null;
  }

  const handleTogglePlay = () => {
    if (frames.length <= 1) return;
    if (!replayPlaying && activeIndex >= frames.length - 1 && frames[0]) {
      setReplayMonth(frames[0].month);
      setReplayPlaying(true);
      return;
    }
    setReplayPlaying(!replayPlaying);
  };

  const handleStep = (delta: number) => {
    if (frames.length === 0) return;
    setReplayPlaying(false);
    const nextIdx = Math.min(frames.length - 1, Math.max(0, activeIndex + delta));
    const target = frames[nextIdx];
    if (target) {
      setReplayMonth(target.month);
    }
  };

  const handleFocusMonthBbox = () => {
    if (!activeFrame?.bbox) return;
    const [minLon, minLat, maxLon, maxLat] = activeFrame.bbox;
    const padLon = Math.max(0.012, (maxLon - minLon) * 0.25);
    const padLat = Math.max(0.012, (maxLat - minLat) * 0.25);
    requestView({
      bbox: [minLon - padLon, minLat - padLat, maxLon + padLon, maxLat + padLat],
      label: `Sebaran banjir ${formatReplayMonthLong(activeFrame.month)}`,
    });
  };

  return (
    <section
      aria-label="Pemutar Replay Historis Banjir"
      className="pointer-events-auto absolute bottom-3 left-1/2 z-20 w-[min(560px,calc(100%-24px))] -translate-x-1/2 rounded-lg border border-border/90 bg-background/95 px-3 py-2.5 shadow-md backdrop-blur-sm"
    >
      {/* Header row: period title + mode segmented toggle + zoom + close */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
          <div className="flex items-baseline gap-2">
            <h2 className="text-xs font-semibold tracking-tight text-foreground tabular-nums">
              {activeFrame ? formatReplayMonthLong(activeFrame.month) : "Replay Historis"}
            </h2>
            {frames.length > 0 && activeIndex >= 0 && (
              <span className="text-[11px] text-muted-foreground tabular-nums">
                {activeIndex + 1} / {frames.length} bulan
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <div
            className="inline-flex rounded-md bg-surface p-0.5"
            role="group"
            aria-label="Mode tampilan replay"
          >
            <button
              type="button"
              aria-pressed={replayMode === "single"}
              onClick={() => setReplayMode("single")}
              className={`rounded px-2 py-0.5 text-[11px] font-medium transition-colors ${
                replayMode === "single"
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Bulan Aktif
            </button>
            <button
              type="button"
              aria-pressed={replayMode === "cumulative"}
              onClick={() => setReplayMode("cumulative")}
              className={`rounded px-2 py-0.5 text-[11px] font-medium transition-colors ${
                replayMode === "cumulative"
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Kumulatif
            </button>
          </div>

          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-6 gap-1 px-1.5 text-[11px]"
            disabled={!activeFrame?.bbox}
            onClick={handleFocusMonthBbox}
            title="Arahkan peta ke sebaran kejadian bulan ini"
          >
            <Crosshair className="h-3 w-3" aria-hidden="true" />
            <span className="hidden sm:inline">Fokus</span>
          </Button>

          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-6 w-6"
            onClick={closeReplay}
            aria-label="Tutup Replay Historis"
            title="Tutup Replay Historis (Esc)"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>

      {/* Body: Loading / Error / Empty / Active Timeline */}
      {isLoading ? (
        <div className="mt-2 flex items-center gap-2 py-3 text-xs text-muted-foreground">
          <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" aria-hidden="true" />
          <span>Memuat linimasa kejadian banjir dan curah hujan...</span>
        </div>
      ) : isError ? (
        <div className="mt-2 flex items-center justify-between gap-2 py-2 text-xs text-danger">
          <span>Gagal memuat linimasa replay historis.</span>
          <Button type="button" variant="outline" size="sm" className="h-6 text-[11px]" onClick={() => void refetch()}>
            Coba lagi
          </Button>
        </div>
      ) : frames.length === 0 ? (
        <p className="mt-2 py-2 text-xs text-muted-foreground">
          Belum ada catatan kejadian banjir historis untuk diputar ulang.
        </p>
      ) : (
        <>
          {/* Inline metrics strip (flat, no nested cards) */}
          {activeFrame && (
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
              <span className="font-semibold text-foreground tabular-nums">
                {replayMode === "cumulative"
                  ? `${cumulativeSummary.eventCount} kejadian kumulatif (${activeFrame.event_count} bulan ini)`
                  : `${activeFrame.event_count} kejadian`}
              </span>
              <span className="tabular-nums">
                {activeFrame.affected_villages_count} desa terdampak
              </span>
              {activeFrame.max_depth_cm !== null && (
                <span className="tabular-nums">
                  Kedalaman maks {activeFrame.max_depth_cm.toFixed(0)} cm
                </span>
              )}
              <span className="inline-flex items-center gap-1 tabular-nums">
                <CloudRain className="h-3 w-3 text-primary" aria-hidden="true" />
                {activeFrame.rainfall_total_mm !== null ? (
                  <>
                    Hujan CHIRPS {activeFrame.rainfall_total_mm.toFixed(1)} mm
                    {activeFrame.rainfall_max_daily_mm !== null
                      ? ` (maks ${activeFrame.rainfall_max_daily_mm.toFixed(1)} mm/hari)`
                      : ""}
                  </>
                ) : (
                  <span>Hujan CHIRPS tersedia mulai Des 2023</span>
                )}
              </span>
            </div>
          )}

          {activeFrame && activeFrame.top_areas.length > 0 && (
            <p className="mt-1 truncate text-[11px] text-muted-foreground">
              Wilayah dominan: <span className="text-foreground">{activeFrame.top_areas.join(", ")}</span>
            </p>
          )}

          {/* Interactive monthly histogram scrubber */}
          <div className="mt-2.5">
            <div
              className="flex h-12 items-end gap-1"
              role="list"
              aria-label="Histogram kejadian banjir per bulan"
            >
              {frames.map((frame, idx) => {
                const isSelected = idx === activeIndex;
                const isInCumulativeRange = replayMode === "cumulative" && idx < activeIndex;
                const heightPct = Math.max(12, Math.round((frame.event_count / maxEventCount) * 100));
                const rainSuffix =
                  frame.rainfall_total_mm !== null
                    ? ` | Hujan CHIRPS ${frame.rainfall_total_mm.toFixed(1)} mm`
                    : "";
                return (
                  <button
                    key={frame.month}
                    type="button"
                    role="listitem"
                    aria-label={`${formatReplayMonthLong(frame.month)}: ${frame.event_count} kejadian`}
                    aria-current={isSelected ? "step" : undefined}
                    onClick={() => {
                      setReplayPlaying(false);
                      setReplayMonth(frame.month);
                    }}
                    title={`${formatReplayMonthLong(frame.month)}: ${frame.event_count} kejadian (${frame.affected_villages_count} desa)${rainSuffix}`}
                    className="group relative flex h-full flex-1 flex-col items-center justify-end rounded-t focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/50"
                  >
                    <span
                      style={{ height: `${heightPct}%` }}
                      className={`w-full rounded-t-xs transition-colors ${
                        isSelected
                          ? "bg-primary"
                          : isInCumulativeRange
                            ? "bg-primary/45 group-hover:bg-primary/70"
                            : "bg-slate-300 group-hover:bg-slate-400"
                      }`}
                    />
                  </button>
                );
              })}
            </div>
            <div className="mt-1 flex items-center justify-between text-[10px] text-muted-foreground tabular-nums">
              <span>{formatReplayMonthShort(frames[0]?.month ?? "")}</span>
              <span>
                {frames.length > 2
                  ? formatReplayMonthShort(frames[Math.floor(frames.length / 2)]?.month ?? "")
                  : ""}
              </span>
              <span>{formatReplayMonthShort(frames[frames.length - 1]?.month ?? "")}</span>
            </div>
          </div>

          {/* Transport controls & scope note */}
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2">
            <div className="flex items-center gap-1">
              <Button
                type="button"
                variant="outline"
                size="icon"
                className="h-7 w-7"
                disabled={activeIndex <= 0}
                onClick={() => handleStep(-1)}
                aria-label="Bulan sebelumnya"
                title="Bulan sebelumnya (Panah Kiri)"
              >
                <SkipBack className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
              <Button
                type="button"
                variant="default"
                size="sm"
                className="h-7 gap-1 px-2.5 text-xs font-medium"
                onClick={handleTogglePlay}
                aria-label={replayPlaying ? "Jeda replay" : "Putar replay"}
                title="Putar atau jeda (Spasi)"
              >
                {replayPlaying ? (
                  <>
                    <Pause className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Jeda</span>
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Putar</span>
                  </>
                )}
              </Button>
              <Button
                type="button"
                variant="outline"
                size="icon"
                className="h-7 w-7"
                disabled={activeIndex >= frames.length - 1}
                onClick={() => handleStep(1)}
                aria-label="Bulan berikutnya"
                title="Bulan berikutnya (Panah Kanan)"
              >
                <SkipForward className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 px-2 text-[11px] font-medium tabular-nums text-muted-foreground hover:text-foreground"
                onClick={() => setReplaySpeedMs(replaySpeedMs === 1600 ? 850 : 1600)}
                title="Ubah kecepatan pemutaran"
              >
                {replaySpeedMs === 1600 ? "1x" : "2x"}
              </Button>
            </div>

            <span className="text-[10px] text-muted-foreground">
              FR-17 Tingkat B · Arsip BPBD D-10 &amp; CHIRPS (non-simulasi hidrodinamika)
            </span>
          </div>
        </>
      )}
    </section>
  );
}
