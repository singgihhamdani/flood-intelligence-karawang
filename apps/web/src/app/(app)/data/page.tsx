import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function DataCatalogPage() {
  return (
    <ModulePlaceholder
      title="Katalog Data & Kualitas (QA)"
      description="Daftar dataset terdaftar, sumber, periode, resolusi, lisensi, label non-resmi (prototype), dan hasil pemeriksaan kualitas impor."
      phaseLabel="Prototype P2"
      tier="prototype"
      explanation="Halaman Katalog Data read-only akan aktif pada tahap P2 setelah migrasi tabel katalog (datasets, data_assets, map_layers, data_quality_checks) dan impor awal PD-01, PD-09, PD-10 melalui CLI."
      requiredData="Migrasi skema katalog P2 & eksekusi CLI import-vector / import-external."
      limitations="Setiap dataset publik non-resmi diberi label 'Non-resmi (prototype)', berstatus visibility=internal, dan diblokir dari publikasi publik (ADR-035)."
    />
  );
}
