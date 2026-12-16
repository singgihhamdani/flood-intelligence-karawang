import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function RiskPage() {
  return (
    <ModulePlaceholder
      title="Risiko & Paparan"
      description="Indeks kerentanan/indikasi risiko per desa berbasis komponen hazard, exposure, dan vulnerability berversi."
      phaseLabel="MVP (Phase 4)"
      tier="mvp"
      explanation="Pada prototype, modul Risk Index penuh diganti dengan peringkat desa transparan berbasis jumlah/luas titik rawan dan estimasi paparan di halaman Titik Rawan Genangan (PROTOTYPE_PLAN §1–§2)."
      requiredData="Kesepakatan bobot indikator dengan pemangku kepentingan & data kerentanan sosial (ADR-026)."
    />
  );
}
