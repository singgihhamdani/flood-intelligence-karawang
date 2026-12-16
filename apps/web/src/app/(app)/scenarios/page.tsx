import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function ScenariosPage() {
  return (
    <ModulePlaceholder
      title="3D Scenario Viewer"
      description="Replay deteksi satelit per tanggal kejadian dan skenario luasan HAND indikatif (Tingkat B), serta hasil model hidraulika (Tingkat C)."
      phaseLabel="MVP (Phase 4–5)"
      tier="mvp"
      explanation="Pada tahap prototype, visualisasi 3D Tingkat A (terrain DEM, titik rawan, batas, dan bangunan di atas terrain) disediakan langsung di Map Explorer. Replay temporal & skenario HAND Tingkat B ditunda ke tahap MVP (PROTOTYPE_PLAN §2)."
      requiredData="DEM COG + HAND (PD-03/04), deteksi per tanggal kejadian, dan observasi muka air resmi BBWS/PJT II."
      limitations="Tidak ada angka kedalaman, kecepatan arus, atau efek intervensi pompa sebelum simulasi hidraulika tervalidasi (Tingkat C, Phase 5) tersedia (ADR-030)."
    />
  );
}
