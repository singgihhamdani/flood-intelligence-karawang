"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FileCheck2,
  Layers,
  Search,
  ShieldAlert,
  X,
} from "lucide-react";

import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useDatasetDetail, useDatasets } from "@/lib/api/queries";
import type { DatasetSummary } from "@/lib/api/types";
import { formatWibDate, formatWibDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

function formatBytes(bytes: number | null): string {
  if (bytes === null || bytes < 0) {
    return "—";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

const GROUP_LABELS: Record<string, string> = {
  administrative: "Batas Administrasi",
  rivers_hydrology: "Sungai & Hidrologi",
  elevation_terrain: "Elevasi & Topografi",
  rainfall: "Curah Hujan",
  satellite_imagery: "Citra & Tutupan Lahan",
  flood_events_detection: "Kejadian & Deteksi",
  inundation_hotspots: "Titik Rawan",
  buildings_population: "Bangunan & Fasilitas",
  risk_exposure: "Paparan & Risiko",
};

const QA_TYPE_LABELS: Record<string, string> = {
  manifest: "Validasi Manifest & ADR-035",
  crs: "Sistem Koordinat (CRS)",
  geometry_validity: "Validitas & Perbaikan Geometri",
  duplicates: "Deduplikasi Fitur",
  extent: "Cakupan Wilayah (AOI)",
  null_values: "Geometri / Nilai Kosong",
  cog_validity: "Validasi Cloud Optimized GeoTIFF",
  nodata_ratio: "Rasio Piksel Nodata",
  value_range: "Rentang Nilai",
  date_range: "Rentang Tanggal",
  attribute_consistency: "Konsistensi Atribut & Artifak",
  freshness: "Kesegaran Data",
};

function DatasetDetailPanel({ slug, onClose }: { slug: string; onClose: () => void }) {
  const { data, isLoading, isError, refetch } = useDatasetDetail(slug);

  return (
    <aside
      aria-label="Detail dataset, versi aset, dan hasil QA"
      className="thin-scrollbar flex h-full flex-col overflow-y-auto rounded-lg border border-border bg-background"
    >
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
          <FileCheck2 className="h-4 w-4 text-primary" aria-hidden="true" />
          <span>Metadata, Versi &amp; Hasil QA</span>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-7 w-7 text-muted-foreground"
          onClick={onClose}
          aria-label="Tutup panel detail dataset"
        >
          <X className="h-4 w-4" />
        </Button>
      </div>

      <div className="p-4 text-xs">
        {isLoading ? (
          <DataStateBoundary state="loading" title="Memuat detail dataset..." />
        ) : isError || !data ? (
          <DataStateBoundary
            state="error"
            title="Gagal memuat detail dataset"
            onRetry={() => void refetch()}
          />
        ) : (
          <div className="divide-y divide-border/80">
            <div className="space-y-2 pb-4">
              <div className="font-mono text-[10px] text-muted-foreground">{data.slug}</div>
              <h2 className="text-sm font-semibold leading-snug text-foreground">{data.name}</h2>
              {data.description && (
                <p className="leading-relaxed text-muted-foreground">{data.description}</p>
              )}
              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                <StatusBadge status={data.status} domain="dataset" />
                <StatusBadge status={data.quality_status} domain="quality" />
                <DataOriginBadge
                  origin={data.data_origin}
                  prototypeSource={data.prototype_source}
                />
              </div>
            </div>

            <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 py-4 text-[11px]">
              <div className="col-span-2">
                <dt className="text-muted-foreground">Penyedia / Sumber</dt>
                <dd className="mt-0.5 font-medium text-foreground">{data.provider}</dd>
              </div>
              {data.source_reference && (
                <div className="col-span-2">
                  <dt className="text-muted-foreground">Rujukan</dt>
                  <dd className="mt-0.5 font-mono text-[10px] text-foreground">
                    {data.source_reference}
                  </dd>
                </div>
              )}
              <div>
                <dt className="text-muted-foreground">Tipe &amp; CRS Asli</dt>
                <dd className="mt-0.5 text-foreground">
                  {data.data_type} · {data.native_crs ?? "—"}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Visibilitas</dt>
                <dd className="mt-0.5 font-mono text-[10px] text-foreground">{data.visibility}</dd>
              </div>
              <div className="col-span-2">
                <dt className="text-muted-foreground">Resolusi / Skala</dt>
                <dd className="mt-0.5 text-foreground">{data.resolution_note ?? "—"}</dd>
              </div>
              {(data.temporal_coverage_start || data.temporal_coverage_end) && (
                <div className="col-span-2">
                  <dt className="text-muted-foreground">Periode Cakupan</dt>
                  <dd className="mt-0.5 tabular-nums text-foreground">
                    {formatWibDate(data.temporal_coverage_start)} s.d.{" "}
                    {formatWibDate(data.temporal_coverage_end)}
                  </dd>
                </div>
              )}
              <div className="col-span-2">
                <dt className="text-muted-foreground">Lisensi</dt>
                <dd className="mt-0.5 text-foreground">{data.license}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Diperoleh</dt>
                <dd className="mt-0.5 tabular-nums text-foreground">
                  {formatWibDateTime(data.last_acquired_at)}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Diproses (WIB)</dt>
                <dd className="mt-0.5 tabular-nums text-foreground">
                  {formatWibDateTime(data.last_processed_at)}
                </dd>
              </div>
            </dl>

            {data.limitations && (
              <div className="py-4 text-[11px]">
                <div className="mb-1 inline-flex items-center gap-1.5 font-semibold text-foreground">
                  <AlertTriangle className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
                  <span>Keterbatasan Data</span>
                </div>
                <p className="border-l-2 border-warning bg-warning/5 px-2.5 py-2 leading-relaxed text-foreground">
                  {data.limitations}
                </p>
              </div>
            )}

            <div className="space-y-2.5 py-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold text-foreground tabular-nums">
                  Artifak &amp; Riwayat Versi ({data.assets.length})
                </h3>
              </div>
              <ul className="space-y-2">
                {data.assets.map((asset) => {
                  const stats =
                    asset.raster_metadata &&
                    typeof asset.raster_metadata.stats === "object" &&
                    asset.raster_metadata.stats !== null
                      ? (asset.raster_metadata.stats as Record<string, number>)
                      : null;

                  return (
                    <li
                      key={asset.id}
                      className="rounded-md border border-border/80 bg-surface/50 p-2.5 text-[11px]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-medium text-foreground">
                          {asset.asset_key}
                        </span>
                        <div className="flex shrink-0 items-center gap-1">
                          <Badge variant="outline" className="font-mono text-[10px]">
                            v{asset.version}
                          </Badge>
                          <Badge
                            variant={asset.is_current ? "success" : "secondary"}
                            className="text-[10px]"
                          >
                            {asset.is_current ? "Aktif" : asset.status}
                          </Badge>
                        </div>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[10px] text-muted-foreground tabular-nums">
                        <span>{asset.asset_type.toUpperCase()}</span>
                        {asset.crs_epsg && <span>EPSG:{asset.crs_epsg}</span>}
                        {asset.resolution_m && <span>{asset.resolution_m} m</span>}
                        <span>{formatBytes(asset.size_bytes)}</span>
                      </div>
                      {asset.checksum_sha256 && (
                        <div
                          className="mt-1 truncate font-mono text-[10px] text-muted-foreground"
                          title={`SHA-256: ${asset.checksum_sha256}`}
                        >
                          SHA-256: {asset.checksum_sha256.slice(0, 16)}…
                        </div>
                      )}
                      {stats && (
                        <div className="mt-1 text-[10px] text-muted-foreground tabular-nums">
                          Min {stats.min} · Rata-rata {stats.mean} · Maks {stats.max}
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>

            <div className="space-y-2.5 pt-4">
              <h3 className="text-xs font-semibold text-foreground tabular-nums">
                Pemeriksaan Kualitas ({data.quality_checks.length})
              </h3>
              {data.quality_checks.length === 0 ? (
                <p className="text-[11px] text-muted-foreground">Belum ada catatan pemeriksaan.</p>
              ) : (
                <ul className="space-y-1.5">
                  {data.quality_checks.map((chk) => (
                    <li
                      key={chk.id}
                      className="flex items-start justify-between gap-2 rounded-md border border-border/70 px-2.5 py-2 text-[11px]"
                    >
                      <div className="min-w-0">
                        <div className="font-medium text-foreground">
                          {QA_TYPE_LABELS[chk.check_type] ?? chk.check_type}
                        </div>
                        {chk.threshold && (
                          <div className="text-[10px] text-muted-foreground">{chk.threshold}</div>
                        )}
                      </div>
                      <StatusBadge
                        status={chk.result}
                        domain="quality"
                        className="shrink-0 text-[10px]"
                      />
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}

export function DataCatalogView() {
  const [search, setSearch] = useState("");
  const [originFilter, setOriginFilter] = useState("");
  const [groupFilter, setGroupFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<"active" | "all" | "archived">("active");
  const [selectedSlug, setSelectedSlug] = useState<string | null>(null);

  const { data, isLoading, isError, refetch } = useDatasets({
    q: search,
    data_origin: originFilter || undefined,
    layer_group: groupFilter || undefined,
  });

  const allDatasets: DatasetSummary[] = data?.data ?? [];
  const archivedCount = allDatasets.filter((d) => d.status === "archived").length;
  const datasets: DatasetSummary[] = allDatasets.filter((d) => {
    if (statusFilter === "active") return d.status !== "archived";
    if (statusFilter === "archived") return d.status === "archived";
    return true;
  });
  const totalDatasets = datasets.length;
  const prototypeCount = datasets.filter((d) => d.prototype_source).length;
  const officialCount = datasets.filter((d) => !d.prototype_source).length;
  const passedCount = datasets.filter((d) => d.quality_status === "passed").length;
  const warningCount = datasets.filter((d) => d.quality_status === "warning").length;

  return (
    <div className="mx-auto max-w-7xl space-y-5 p-4 md:p-6">
      <PageHeader
        title="Katalog Data & Kualitas (QA)"
        description="Inventaris read-only seluruh dataset terimpor di PostGIS & storage lokal beserta sumber, lisensi, versi, status non-resmi (prototype), dan hasil pemeriksaan QA."
        badges={
          <>
            <Badge variant="default">Prototype P5</Badge>
            <Badge variant="outline" className="tabular-nums">
              {totalDatasets} dataset terdaftar
            </Badge>
          </>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-border bg-background p-3.5">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Database className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>Dataset Terdaftar</span>
          </div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-foreground">
            {totalDatasets}
          </div>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            {officialCount} resmi/satelit · {prototypeCount} non-resmi (arsip: {archivedCount})
          </p>
        </div>

        <div className="rounded-lg border border-border bg-background p-3.5">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <CheckCircle2 className="h-3.5 w-3.5 text-success" aria-hidden="true" />
            <span>Lolos QA Penuh</span>
          </div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-foreground">
            {passedCount}
          </div>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            CRS, checksum SHA-256, geometri, extent, &amp; COG valid
          </p>
        </div>

        <div className="rounded-lg border border-border bg-background p-3.5">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <AlertTriangle className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
            <span>Dengan Catatan QA</span>
          </div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-foreground">
            {warningCount}
          </div>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            Perbaikan geometri, duplikat, atau artifak opsional dicatat
          </p>
        </div>

        <div className="rounded-lg border border-border bg-background p-3.5">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <ShieldAlert className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
            <span>Sumber Non-resmi (Prototype)</span>
          </div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-foreground">
            {prototypeCount}
          </div>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            Visibility terkunci <code className="font-mono">internal</code> (ADR-035)
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-background p-3">
        <div className="relative min-w-56 flex-1">
          <Search
            className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground"
            aria-hidden="true"
          />
          <input
            type="search"
            aria-label="Cari dataset berdasarkan nama, slug, penyedia, atau rujukan"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Cari nama dataset, slug, penyedia, atau rujukan..."
            className="h-8 w-full rounded-md border border-input bg-surface/60 pl-8 pr-3 text-xs text-foreground outline-none focus:border-primary focus:bg-background"
          />
        </div>

        <select
          aria-label="Filter grup layer"
          value={groupFilter}
          onChange={(e) => setGroupFilter(e.target.value)}
          className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground"
        >
          <option value="">Semua Grup</option>
          {Object.entries(GROUP_LABELS).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter asal data"
          value={originFilter}
          onChange={(e) => setOriginFilter(e.target.value)}
          className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground"
        >
          <option value="">Semua Asal Data</option>
          <option value="reported">Laporan</option>
          <option value="processed">Hasil olahan</option>
          <option value="satellite_estimate">Estimasi satelit</option>
          <option value="observed">Observasi</option>
          <option value="modeled">Estimasi model</option>
        </select>

        <select
          aria-label="Filter status dataset"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as "active" | "all" | "archived")}
          className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground"
        >
          <option value="active">Dataset Aktif ({allDatasets.length - archivedCount})</option>
          <option value="all">Semua ({allDatasets.length})</option>
          <option value="archived">Diarsipkan / Tergantikan ({archivedCount})</option>
        </select>
      </div>

      <div
        className={cn(
          "grid gap-4",
          selectedSlug ? "lg:grid-cols-[minmax(0,1fr)_390px]" : "grid-cols-1",
        )}
      >
        <div className="overflow-hidden rounded-lg border border-border bg-background">
          {isLoading ? (
            <div className="p-6">
              <DataStateBoundary state="loading" title="Memuat katalog dataset dari PostGIS..." />
            </div>
          ) : isError ? (
            <div className="p-6">
              <DataStateBoundary
                state="error"
                title="Gagal memuat /api/v1/datasets"
                onRetry={() => void refetch()}
              />
            </div>
          ) : datasets.length === 0 ? (
            <div className="p-6">
              <DataStateBoundary
                state="empty"
                title="Belum ada dataset yang cocok"
                description="Jalankan CLI impor (import-vector / import-external) atau ubah kata kunci filter."
              />
            </div>
          ) : (
            <div className="divide-y divide-border">
              {datasets.map((ds) => {
                const isSelected = selectedSlug === ds.slug;
                return (
                  <button
                    key={ds.id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => setSelectedSlug(isSelected ? null : ds.slug)}
                    className={cn(
                      "flex w-full flex-col gap-2 px-4 py-3.5 text-left transition-colors hover:bg-surface/80",
                      isSelected && "bg-accent/50 hover:bg-accent/60",
                    )}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-foreground">{ds.name}</span>
                          <Badge variant="outline" className="font-mono text-[10px]">
                            v{ds.latest_version}
                          </Badge>
                        </div>
                        <p className="mt-0.5 text-xs text-muted-foreground">
                          {ds.provider}
                          {ds.source_reference ? ` · ${ds.source_reference}` : ""}
                        </p>
                      </div>

                      <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                        <StatusBadge status={ds.status} domain="dataset" />
                        <StatusBadge status={ds.quality_status} domain="quality" />
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <DataOriginBadge
                        origin={ds.data_origin}
                        prototypeSource={ds.prototype_source}
                      />
                      {ds.layer_group && (
                        <Badge variant="outline" className="text-[10px]">
                          <Layers className="h-2.5 w-2.5" aria-hidden="true" />
                          {GROUP_LABELS[ds.layer_group] ?? ds.layer_group}
                        </Badge>
                      )}
                      {ds.resolution_note && (
                        <span className="text-[11px] text-muted-foreground tabular-nums">
                          Resolusi: <span className="text-foreground">{ds.resolution_note}</span>
                        </span>
                      )}
                      {(ds.temporal_coverage_start || ds.temporal_coverage_end) && (
                        <span className="text-[11px] text-muted-foreground tabular-nums">
                          Periode:{" "}
                          <span className="text-foreground">
                            {formatWibDate(ds.temporal_coverage_start)} s.d.{" "}
                            {formatWibDate(ds.temporal_coverage_end)}
                          </span>
                        </span>
                      )}
                      <span className="text-[11px] text-muted-foreground">
                        Lisensi: <span className="text-foreground">{ds.license}</span>
                      </span>
                      <span className="ml-auto text-[11px] tabular-nums text-muted-foreground">
                        {ds.asset_count} aset · {formatWibDateTime(ds.last_processed_at)}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {selectedSlug && (
          <DatasetDetailPanel slug={selectedSlug} onClose={() => setSelectedSlug(null)} />
        )}
      </div>
    </div>
  );
}
