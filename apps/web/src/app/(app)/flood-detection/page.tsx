import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function FloodDetectionPage() {
  return (
    <ModulePlaceholder
      title="Deteksi Satelit (Per Kejadian)"
      description="Workflow deteksi genangan on-demand pre/post Sentinel-1 pada orbit relatif yang sama dan verifikasi kandidat."
      phaseLabel="MVP (Phase 4)"
      tier="mvp"
      explanation="Deteksi per kejadian yang dipicu dari UI dan pembandingan pre/post berdampingan ditunda ke MVP (membutuhkan worker Celery + Redis). Pada prototype, deteksi arsip Sentinel-1 diproses melalui Notebook Colab N4–N5 untuk membentuk Titik Rawan Genangan."
      requiredData="Worker Celery/Redis (Phase 3B), arsip & baseline musiman Sentinel-1 (ADR-025)."
    />
  );
}
