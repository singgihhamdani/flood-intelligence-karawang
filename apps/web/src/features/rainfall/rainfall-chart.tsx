"use client";

import { useMemo, useState } from "react";

import type { RainfallPoint } from "@/lib/api/types";
import { formatNumberId } from "@/lib/format";

interface RainfallChartProps {
  series: RainfallPoint[];
  showRolling3d: boolean;
  showRolling7d: boolean;
  showRolling30d: boolean;
}

export function RainfallChart({
  series,
  showRolling3d,
  showRolling7d,
  showRolling30d,
}: RainfallChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const metrics = useMemo(() => {
    if (series.length === 0) {
      return null;
    }
    const maxDaily = Math.max(10, ...series.map((p) => p.mean_mm));
    let maxRolling = 10;
    for (const p of series) {
      if (showRolling3d && p.rolling_3d_mm > maxRolling) {
        maxRolling = p.rolling_3d_mm;
      }
      if (showRolling7d && p.rolling_7d_mm > maxRolling) {
        maxRolling = p.rolling_7d_mm;
      }
      if (showRolling30d && p.rolling_30d_mm > maxRolling) {
        maxRolling = p.rolling_30d_mm;
      }
    }
    return {
      maxDaily: Math.ceil(maxDaily / 10) * 10,
      maxRolling: Math.ceil(maxRolling / 25) * 25,
    };
  }, [series, showRolling3d, showRolling7d, showRolling30d]);

  if (!metrics || series.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center rounded-md border border-dashed border-border text-xs text-muted-foreground">
        Tidak ada data curah hujan untuk rentang tanggal yang dipilih.
      </div>
    );
  }

  const width = 920;
  const height = 280;
  const padLeft = 44;
  const padRight = 52;
  const padTop = 18;
  const padBottom = 34;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const n = series.length;
  const xFor = (idx: number) => (n === 1 ? padLeft + plotW / 2 : padLeft + (idx / (n - 1)) * plotW);
  const yDaily = (val: number) => padTop + plotH - (val / metrics.maxDaily) * plotH;
  const yRoll = (val: number) => padTop + plotH - (val / metrics.maxRolling) * plotH;

  const barWidth = Math.max(1.5, Math.min(12, plotW / Math.max(n, 1) - 0.8));

  const buildPolyline = (getter: (p: RainfallPoint) => number) =>
    series.map((p, idx) => `${xFor(idx).toFixed(1)},${yRoll(getter(p)).toFixed(1)}`).join(" ");

  const yTicks = [0, 0.25, 0.5, 0.75, 1];
  const labelIndices = Array.from(
    new Set([0, Math.floor(n * 0.25), Math.floor(n * 0.5), Math.floor(n * 0.75), n - 1]),
  ).filter((i) => i >= 0 && i < n);

  const activePoint = hoverIdx !== null ? series[hoverIdx] : series[n - 1];

  return (
    <div className="space-y-2">
      {/* Live Readout Strip */}
      {activePoint && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border/70 bg-surface/50 px-3 py-1.5 text-xs tabular-nums">
          <span className="font-semibold text-foreground">
            {activePoint.date} <span className="font-normal text-muted-foreground">(UTC)</span>
          </span>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-foreground">
              Harian: <strong>{formatNumberId(activePoint.mean_mm, 1)} mm</strong>
              {activePoint.max_mm !== null && (
                <span className="text-muted-foreground">
                  {" "}
                  (maks piksel {formatNumberId(activePoint.max_mm, 1)} mm)
                </span>
              )}
            </span>
            {showRolling3d && (
              <span className="text-sky-700">
                3h: <strong>{formatNumberId(activePoint.rolling_3d_mm, 1)} mm</strong>
              </span>
            )}
            {showRolling7d && (
              <span className="text-amber-700">
                7h: <strong>{formatNumberId(activePoint.rolling_7d_mm, 1)} mm</strong>
              </span>
            )}
            {showRolling30d && (
              <span className="text-indigo-700">
                30h: <strong>{formatNumberId(activePoint.rolling_30d_mm, 1)} mm</strong>
              </span>
            )}
          </div>
        </div>
      )}

      <div className="relative w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-64 w-full min-w-[540px] select-none"
          role="img"
          aria-label="Grafik curah hujan harian dan akumulasi 3, 7, 30 hari CHIRPS"
          onMouseLeave={() => setHoverIdx(null)}
          onMouseMove={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const relX = ((e.clientX - rect.left) / rect.width) * width;
            const norm = (relX - padLeft) / plotW;
            const idx = Math.max(0, Math.min(n - 1, Math.round(norm * (n - 1))));
            setHoverIdx(idx);
          }}
        >
          {/* Horizontal grid lines + left (daily) & right (rolling) ticks */}
          {yTicks.map((t) => {
            const y = padTop + plotH - t * plotH;
            const dailyTick = metrics.maxDaily * t;
            const rollTick = metrics.maxRolling * t;
            return (
              <g key={t}>
                <line
                  x1={padLeft}
                  x2={width - padRight}
                  y1={y}
                  y2={y}
                  stroke="#E2E8F0"
                  strokeWidth={1}
                  strokeDasharray={t === 0 ? undefined : "3 3"}
                />
                <text
                  x={padLeft - 6}
                  y={y + 3}
                  textAnchor="end"
                  className="fill-slate-500 text-[10px]"
                >
                  {dailyTick.toFixed(0)}
                </text>
                {(showRolling3d || showRolling7d || showRolling30d) && (
                  <text
                    x={width - padRight + 6}
                    y={y + 3}
                    textAnchor="start"
                    className="fill-slate-500 text-[10px]"
                  >
                    {rollTick.toFixed(0)}
                  </text>
                )}
              </g>
            );
          })}

          {/* Axis unit titles */}
          <text x={padLeft} y={11} className="fill-slate-500 text-[9px] font-medium">
            mm/hari
          </text>
          {(showRolling3d || showRolling7d || showRolling30d) && (
            <text
              x={width - padRight}
              y={11}
              textAnchor="end"
              className="fill-slate-500 text-[9px] font-medium"
            >
              akumulasi (mm)
            </text>
          )}

          {/* Daily Rainfall Bars */}
          {series.map((p, idx) => {
            const x = xFor(idx) - barWidth / 2;
            const y = yDaily(p.mean_mm);
            const h = Math.max(0, padTop + plotH - y);
            const isHovered = hoverIdx === idx;
            return (
              <rect
                key={p.date}
                x={x}
                y={y}
                width={barWidth}
                height={h}
                rx={1}
                fill={isHovered ? "#1D4ED8" : p.mean_mm >= 50 ? "#1E40AF" : "#60A5FA"}
                opacity={isHovered ? 1 : 0.78}
              />
            );
          })}

          {/* Rolling accumulation lines */}
          {showRolling3d && (
            <polyline
              fill="none"
              stroke="#0284C7"
              strokeWidth={1.6}
              points={buildPolyline((p) => p.rolling_3d_mm)}
            />
          )}
          {showRolling7d && (
            <polyline
              fill="none"
              stroke="#D97706"
              strokeWidth={2}
              points={buildPolyline((p) => p.rolling_7d_mm)}
            />
          )}
          {showRolling30d && (
            <polyline
              fill="none"
              stroke="#4F46E5"
              strokeWidth={1.8}
              strokeDasharray="4 2"
              points={buildPolyline((p) => p.rolling_30d_mm)}
            />
          )}

          {/* Hover vertical guideline */}
          {hoverIdx !== null && (
            <line
              x1={xFor(hoverIdx)}
              x2={xFor(hoverIdx)}
              y1={padTop}
              y2={padTop + plotH}
              stroke="#0F172A"
              strokeWidth={1}
              strokeDasharray="2 2"
              opacity={0.5}
            />
          )}

          {/* X-axis date ticks */}
          {labelIndices.map((idx) => {
            const point = series[idx];
            if (!point) {
              return null;
            }
            return (
              <text
                key={idx}
                x={xFor(idx)}
                y={height - 10}
                textAnchor={idx === 0 ? "start" : idx === n - 1 ? "end" : "middle"}
                className="fill-slate-500 text-[10px]"
              >
                {point.date}
              </text>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
