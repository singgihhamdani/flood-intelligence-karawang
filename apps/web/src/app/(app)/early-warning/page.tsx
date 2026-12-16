import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function EarlyWarningPage() {
  return (
    <ModulePlaceholder
      title="Early Warning Workflow"
      description="Alur persetujuan peringatan dini berjenjang yang terotorisasi oleh instansi berwenang."
      phaseLabel="Phase 5 (Bergerbang)"
      tier="phase5"
      explanation="Platform ini adalah sistem pendukung keputusan — bukan sistem peringatan dini resmi. Workflow peringatan hanya diaktifkan di Phase 5 setelah mekanisme otorisasi instansi berwenang (BPBD / BBWS / Pemkab) ditetapkan."
      requiredData="Mekanisme otorisasi resmi instansi, model/ambang tervalidasi, dan inventaris sistem peringatan eksisting DAS Citarum."
    />
  );
}
