import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function FloodHistoryPage() {
  return (
    <ModulePlaceholder
      title="Histori Kejadian Banjir"
      description="Katalog kejadian banjir terverifikasi, bukti foto/dokumen, dan filter multi-dimensi."
      phaseLabel="MVP (Phase 4)"
      tier="mvp"
      explanation="Pada prototype, impor rekap BNPB DIBI dan input manual sederhana oleh analyst disediakan untuk menautkan bukti kejadian (E2) ke Titik Rawan Genangan di P4. Workflow verifikasi penuh dan manajemen bukti foto dijadwalkan pada MVP."
      requiredData="Data kejadian BPBD Kabupaten Karawang / BNPB DIBI (PD-13)."
    />
  );
}
