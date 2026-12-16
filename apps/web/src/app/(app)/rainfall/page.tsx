import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function RainfallPage() {
  return (
    <ModulePlaceholder
      title="Curah Hujan (DAS Citarum & Karawang)"
      description="Grafik curah hujan harian dan akumulasi 3/7/30 hari per sub-DAS (hulu, zona waduk, hilir, lokal) serta per kecamatan."
      phaseLabel="Prototype P4"
      tier="prototype"
      explanation="Data CSV harian CHIRPS V3 3 tahun terakhir (PD-05) sudah siap di data/inbox dan akan diimpor ke tabel rainfall_observations bersama sub-DAS (PD-02) dan kecamatan (PD-01) pada tahap P2–P4."
      requiredData="PD-01 (30 kecamatan), PD-02 (10 sub-DAS Citarum & lokal), PD-05 (CHIRPS V3 harian)."
      limitations="CHIRPS adalah estimasi berbasis satelit (±5,5 km, hari UTC). Hujan hulu DAS Citarum dimoderasi kaskade waduk Saguling–Cirata–Jatiluhur sehingga tidak berbanding lurus dengan banjir hilir di Karawang."
    />
  );
}
