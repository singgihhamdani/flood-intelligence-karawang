"use client";

import { useEffect } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Database, X, XCircle } from "lucide-react";

import { Button } from "@/components/ui/button";

interface PrototypeLimitationsModalProps {
  open: boolean;
  onClose: () => void;
}

export function PrototypeLimitationsModal({ open, onClose }: PrototypeLimitationsModalProps) {
  useEffect(() => {
    if (!open) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-4 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="prototype-limitations-title"
    >
      <div
        className="flex max-h-[88vh] w-full max-w-xl flex-col overflow-hidden rounded-xl border border-border bg-background shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-border bg-warning/10 px-5 py-3.5">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
            <div>
              <h2
                id="prototype-limitations-title"
                className="text-sm font-semibold text-foreground"
              >
                Ringkasan Keterbatasan Prototype — Kabupaten Karawang
              </h2>
              <p className="mt-0.5 text-[11px] text-muted-foreground">
                Status: <strong className="text-foreground">Prototype — data non-resmi</strong> ·
                Metodologi <code className="font-mono">v0-prototype</code> (belum divalidasi formal)
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup ringkasan keterbatasan prototype"
            className="rounded p-1 text-muted-foreground hover:bg-background/80 hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="thin-scrollbar space-y-4 overflow-y-auto px-5 py-4 text-xs leading-relaxed text-foreground">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-lg border border-success/30 bg-success/5 p-3">
              <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-foreground">
                <CheckCircle2 className="h-3.5 w-3.5 text-success" aria-hidden="true" />
                <span>Apa Arti Titik Rawan Ini?</span>
              </div>
              <ul className="list-disc space-y-1 pl-4 text-[11px] text-muted-foreground">
                <li>
                  Indikasi lokasi yang berulang kali menunjukkan sinyal anomali permukaan air pada
                  arsip radar satelit Sentinel-1 (9 tahun, 2017-2025) dibanding kondisi musiman
                  normalnya.
                </li>
                <li>
                  Alat bantu penyaringan awal &amp; prioritas peninjauan lapangan bersama konteks
                  lahan (permukiman, sawah, tambak) dan indikator topografi.
                </li>
              </ul>
            </div>

            <div className="rounded-lg border border-danger/30 bg-danger/5 p-3">
              <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-foreground">
                <XCircle className="h-3.5 w-3.5 text-danger" aria-hidden="true" />
                <span>Yang BUKAN Ditampilkan</span>
              </div>
              <ul className="list-disc space-y-1 pl-4 text-[11px] text-muted-foreground">
                <li>Bukan peta resmi rawan banjir BPBD/BNPB atau dasar publikasi hukum.</li>
                <li>
                  Bukan sistem peringatan dini (early warning) atau prediksi/prakiraan banjir.
                </li>
                <li>
                  Bukan angka probabilitas banjir, kedalaman genangan (cm/m), atau waktu tiba air
                  (lead time).
                </li>
                <li>
                  Bukan data korban terdampak aktual atau sensus penduduk BPS (paparan adalah
                  estimasi).
                </li>
              </ul>
            </div>
          </div>

          <div className="space-y-2 rounded-lg border border-border bg-surface/60 p-3 text-[11px]">
            <div className="font-semibold text-foreground">Catatan Sumber Data &amp; Teknis</div>
            <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
              <li>
                <strong className="text-foreground">Akses internal (ADR-035):</strong> Seluruh
                dataset sumber publik non-resmi (HDX batas wilayah, OSM sungai/fasilitas, Open
                Buildings v3, WorldPop 100 m) terkunci pada visibilitas{" "}
                <code className="font-mono">internal</code>.
              </li>
              <li>
                <strong className="text-foreground">Bias radar &amp; lahan:</strong> Genangan sawah
                irigasi dipisahkan secara default. Pada kawasan padat/industri, atap datar atau
                bayangan bangunan dapat memicu peringatan semu (ditandai flag kehati-hatian) dan
                wajib diverifikasi analis.
              </li>
              <li>
                <strong className="text-foreground">Hujan &amp; waduk Citarum:</strong> Curah hujan
                CHIRPS adalah estimasi satelit (±5,5 km), bukan penakar hujan BMKG. Aliran hulu
                Citarum dimoderasi kaskade waduk Saguling–Cirata–Jatiluhur.
              </li>
              <li>
                <strong className="text-foreground">Visualisasi 3D:</strong> Terrain memakai DEM
                Copernicus GLO-30 (30 m) dengan tinggi ekstrusi bangunan default indikatif (4–4,5 m,
                bukan pengukuran LiDAR).
              </li>
            </ul>
          </div>

          <p className="text-[11px] text-muted-foreground">
            Dokumen cetak 1 halaman untuk paparan BPBD/instansi tersedia di repositori:{" "}
            <code className="rounded bg-surface px-1 py-0.5 font-mono text-[10px] text-foreground">
              docs/demo/LEMBAR_KETERBATASAN_PROTOTYPE.md
            </code>
            .
          </p>
        </div>

        <div className="flex items-center justify-between gap-2 border-t border-border bg-surface/50 px-5 py-3">
          <Button asChild variant="outline" size="sm" className="h-8 text-xs" onClick={onClose}>
            <Link href="/data">
              <Database className="h-3.5 w-3.5" aria-hidden="true" />
              Buka Katalog Data &amp; QA
            </Link>
          </Button>
          <Button type="button" size="sm" className="h-8 text-xs" onClick={onClose}>
            Mengerti
          </Button>
        </div>
      </div>
    </div>
  );
}
