import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function HotspotsPage() {
  return (
    <ModulePlaceholder
      title="Titik Rawan Genangan"
      description="Peta & daftar lokasi dengan bukti berulang atau indikasi kuat genangan (E1 satelit, E2 laporan, E3 fisik), review analyst, dan peringkat desa."
      phaseLabel="Prototype P4"
      tier="prototype"
      explanation="Modul inti Titik Rawan Genangan (FR-16) akan menampilkan frekuensi deteksi Sentinel-1, konteks lahan (permukiman/sawah/tambak), indikator fisik HAND, paparan bangunan/penduduk/fasilitas, dan workflow review ber-audit setelah tahap impor & pengolahan arsip Sentinel-1 selesai."
      requiredData="PD-01 (batas desa), PD-07/PD-08 (arsip & kandidat Sentinel-1 dari N4–N5), PD-04 (HAND), PD-11/PD-12/PD-10 (paparan), PD-13 (kejadian)."
      limitations="Titik rawan genangan adalah indikasi berbasis bukti historis — bukan probabilitas banjir dan bukan prediksi kedalaman."
    />
  );
}
