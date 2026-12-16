import { AlertTriangle, Layers, ShieldAlert } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ReadinessPanel } from "@/features/system/readiness-panel";
import { publicEnv } from "@/lib/config/env";

export default function HomePage() {
  return (
    <div className="min-h-screen bg-surface">
      {publicEnv.NEXT_PUBLIC_PROTOTYPE_MODE && (
        <div
          role="banner"
          className="border-b border-warning/30 bg-warning/10 px-6 py-2 text-xs text-foreground"
        >
          <div className="mx-auto flex max-w-5xl items-center gap-2">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
            <span>
              <strong>Prototype — data non-resmi:</strong> Lingkungan pengembangan lokal untuk pilot
              Kabupaten Karawang. Bukan sistem peringatan dini resmi.
            </span>
          </div>
        </div>
      )}

      <main className="mx-auto max-w-5xl space-y-6 px-6 py-8">
        <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-5">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="default">Tahap P0 · Fondasi</Badge>
              <Badge variant="outline" className="tabular-nums">
                Wilayah: {publicEnv.NEXT_PUBLIC_DEFAULT_REGION_CODE}
              </Badge>
              <Badge variant="secondary">Env: {publicEnv.NEXT_PUBLIC_APP_ENV}</Badge>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">
              Flood Intelligence Platform — Kabupaten Karawang
            </h1>
            <p className="max-w-2xl text-sm text-muted-foreground">
              Kerangka fondasi frontend (Next.js App Router, TypeScript strict, Tailwind CSS,
              shadcn/ui, Inter) terhubung same-origin ke FastAPI dan PostGIS.
            </p>
          </div>
        </header>

        <ReadinessPanel />

        <section className="grid gap-4 md:grid-cols-2" aria-label="Status modul prototype">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
                Map Explorer &amp; Katalog Layer
              </CardTitle>
              <CardDescription>Dijadwalkan pada tahap P1–P2</CardDescription>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Data spasial dan layer peta belum tersedia pada tahap P0. Shell aplikasi, MapLibre
              2D/3D, dan registry layer akan dibangun pada tahap P1, dilanjutkan impor batas
              administrasi Kabupaten Karawang pada P2.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 text-primary" aria-hidden="true" />
                Prinsip Keterbukaan Data
              </CardTitle>
              <CardDescription>PRD v1.1 &amp; ADR-010 / ADR-035</CardDescription>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Tidak ada angka simulasi, kedalaman genangan, atau KPI fiktif yang ditampilkan. Setiap
              indikator tanpa data sumber menampilkan status{" "}
              <span className="font-medium text-foreground">Data belum tersedia</span> hingga data
              terverifikasi diimpor dan tercatat di katalog.
            </CardContent>
          </Card>
        </section>
      </main>
    </div>
  );
}
