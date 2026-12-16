import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function ForecastingPage() {
  return (
    <ModulePlaceholder
      title="Forecasting & Hasil Model"
      description="Integrasi hasil simulasi hidrologi/hidraulika terkalibrasi (HEC-HMS / HEC-RAS 2D) dengan metrik validasi dan ketidakpastian."
      phaseLabel="Phase 5 (Bergerbang)"
      tier="phase5"
      explanation="Fitur Forecasting dikunci di balik gerbang Phase 5 (IMPLEMENTATION_PLAN §3). Platform tidak menampilkan prakiraan banjir atau kedalaman simulasi sebelum model terkalibrasi, tervalidasi, dan inventaris sistem eksisting DAS Citarum selesai."
      requiredData="Observasi muka air & debit (BBWS/PJT II), aturan operasi waduk, geometri tanggul/sungai, DEM detail, dan hasil model tervalidasi."
    />
  );
}
