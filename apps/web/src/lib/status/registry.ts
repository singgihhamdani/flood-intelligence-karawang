import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  Clock,
  Compass,
  Database,
  Eye,
  FileEdit,
  FileWarning,
  FlaskConical,
  HelpCircle,
  Loader2,
  MapPin,
  Radio,
  Satellite,
  ShieldCheck,
  Sliders,
  XCircle,
  type LucideIcon,
} from "lucide-react";

export type StatusTone = "default" | "secondary" | "outline" | "success" | "warning" | "danger";

export interface StatusDescriptor {
  label: string;
  tone: StatusTone;
  icon: LucideIcon;
  description?: string;
}

export type DatasetLayerStatus =
  "draft" | "processing" | "available" | "stale" | "failed" | "archived" | "unavailable";

export type DataOrigin =
  "observed" | "reported" | "satellite_estimate" | "processed" | "modeled" | "demo";

export type HotspotEvidenceClass =
  "confirmed" | "satellite_indicated" | "reported" | "topographic_potential";

export type ReviewStatus =
  | "unreviewed"
  | "under_review"
  | "confirmed"
  | "verified"
  | "rejected"
  | "unknown"
  | "satellite_detected";

export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled";
export type QualityStatus = "unchecked" | "passed" | "warning" | "failed";

export const DATASET_LAYER_STATUS_REGISTRY: Record<DatasetLayerStatus, StatusDescriptor> = {
  available: {
    label: "Tersedia",
    tone: "success",
    icon: CheckCircle2,
    description: "Data tersedia dan dapat ditampilkan.",
  },
  stale: {
    label: "Perlu pembaruan",
    tone: "warning",
    icon: Clock,
    description: "Data melewati interval pembaruan yang diharapkan.",
  },
  processing: {
    label: "Diproses",
    tone: "default",
    icon: Loader2,
    description: "Sedang dalam proses pengolahan atau impor.",
  },
  draft: {
    label: "Draf",
    tone: "secondary",
    icon: FileEdit,
    description: "Belum dipublikasikan untuk pengguna operasional.",
  },
  unavailable: {
    label: "Data belum tersedia",
    tone: "secondary",
    icon: AlertTriangle,
    description: "Data sumber belum diimpor ke database.",
  },
  failed: {
    label: "Gagal",
    tone: "danger",
    icon: XCircle,
    description: "Terjadi kegagalan pada proses impor atau QA.",
  },
  archived: {
    label: "Diarsipkan",
    tone: "outline",
    icon: Archive,
    description: "Versi lama yang telah digantikan (superseded).",
  },
};

export const DATA_ORIGIN_REGISTRY: Record<DataOrigin, StatusDescriptor> = {
  observed: {
    label: "Observasi",
    tone: "success",
    icon: Radio,
    description: "Pengukuran langsung dari alat/stasiun (mis. BMKG, AWLR).",
  },
  reported: {
    label: "Laporan",
    tone: "secondary",
    icon: FileWarning,
    description: "Laporan instansi, survei, atau data referensi komunitas.",
  },
  satellite_estimate: {
    label: "Estimasi satelit",
    tone: "default",
    icon: Satellite,
    description: "Estimasi berbasis penginderaan jauh satelit (bukan alat ukur darat).",
  },
  processed: {
    label: "Hasil olahan",
    tone: "outline",
    icon: Sliders,
    description: "Turunan terproses melalui metode terdokumentasi dan berversi.",
  },
  modeled: {
    label: "Estimasi model",
    tone: "warning",
    icon: Compass,
    description: "Keluaran model atau estimasi machine learning/spasial.",
  },
  demo: {
    label: "DEMO DATA",
    tone: "danger",
    icon: FlaskConical,
    description: "Data uji sintetis untuk pengembangan UI; bukan data nyata.",
  },
};

export const PROTOTYPE_SOURCE_DESCRIPTOR: StatusDescriptor = {
  label: "Non-resmi (prototype)",
  tone: "warning",
  icon: AlertTriangle,
  description:
    "Sumber publik non-resmi untuk tahap prototype; tidak untuk publikasi resmi (ADR-035).",
};

export const HOTSPOT_EVIDENCE_REGISTRY: Record<HotspotEvidenceClass, StatusDescriptor> = {
  confirmed: {
    label: "Terkonfirmasi",
    tone: "danger",
    icon: ShieldCheck,
    description: "Didukung bukti satelit berulang (E1) dan laporan terverifikasi (E2).",
  },
  satellite_indicated: {
    label: "Terindikasi satelit",
    tone: "warning",
    icon: Satellite,
    description: "Terdeteksi berulang pada arsip Sentinel-1 (E1), belum ada laporan tertaut.",
  },
  reported: {
    label: "Dilaporkan",
    tone: "default",
    icon: MapPin,
    description: "Berdasarkan laporan kejadian (E2) tanpa dukungan deteksi satelit.",
  },
  topographic_potential: {
    label: "Potensi topografis",
    tone: "secondary",
    icon: Compass,
    description: "Hanya berdasarkan indikator fisik/topografi (E3); bukan catatan banjir.",
  },
};

export const REVIEW_STATUS_REGISTRY: Record<ReviewStatus, StatusDescriptor> = {
  unreviewed: { label: "Belum direview", tone: "secondary", icon: Clock },
  satellite_detected: { label: "Deteksi satelit", tone: "warning", icon: Satellite },
  under_review: { label: "Sedang direview", tone: "default", icon: Eye },
  confirmed: { label: "Terkonfirmasi", tone: "success", icon: CheckCircle2 },
  verified: { label: "Terverifikasi", tone: "success", icon: ShieldCheck },
  rejected: { label: "Ditolak", tone: "danger", icon: XCircle },
  unknown: { label: "Belum cukup bukti", tone: "outline", icon: HelpCircle },
};

export const JOB_STATUS_REGISTRY: Record<JobStatus, StatusDescriptor> = {
  queued: { label: "Antre", tone: "secondary", icon: Clock },
  running: { label: "Berjalan", tone: "default", icon: Loader2 },
  completed: { label: "Selesai", tone: "success", icon: CheckCircle2 },
  failed: { label: "Gagal", tone: "danger", icon: XCircle },
  cancelled: { label: "Dibatalkan", tone: "outline", icon: Archive },
};

export const QUALITY_STATUS_REGISTRY: Record<QualityStatus, StatusDescriptor> = {
  unchecked: { label: "Belum dicek", tone: "secondary", icon: Database },
  passed: { label: "Lolos QA", tone: "success", icon: CheckCircle2 },
  warning: { label: "Peringatan QA", tone: "warning", icon: AlertTriangle },
  failed: { label: "Gagal QA", tone: "danger", icon: XCircle },
};

export type AnyStatusKey =
  DatasetLayerStatus | HotspotEvidenceClass | ReviewStatus | JobStatus | QualityStatus;

export type StatusDomain = "dataset" | "evidence" | "review" | "job" | "quality";

const DOMAIN_REGISTRIES: Record<StatusDomain, Record<string, StatusDescriptor>> = {
  dataset: DATASET_LAYER_STATUS_REGISTRY,
  evidence: HOTSPOT_EVIDENCE_REGISTRY,
  review: REVIEW_STATUS_REGISTRY,
  job: JOB_STATUS_REGISTRY,
  quality: QUALITY_STATUS_REGISTRY,
};

const COMBINED_STATUS_MAP: Record<string, StatusDescriptor> = {
  ...QUALITY_STATUS_REGISTRY,
  ...JOB_STATUS_REGISTRY,
  ...REVIEW_STATUS_REGISTRY,
  ...HOTSPOT_EVIDENCE_REGISTRY,
  ...DATASET_LAYER_STATUS_REGISTRY,
};

export function getStatusDescriptor(status: string, domain?: StatusDomain): StatusDescriptor {
  if (domain && DOMAIN_REGISTRIES[domain][status]) {
    return DOMAIN_REGISTRIES[domain][status];
  }
  return (
    COMBINED_STATUS_MAP[status] ?? {
      label: status,
      tone: "secondary",
      icon: HelpCircle,
    }
  );
}

export function getDataOriginDescriptor(origin: DataOrigin): StatusDescriptor {
  return DATA_ORIGIN_REGISTRY[origin];
}
