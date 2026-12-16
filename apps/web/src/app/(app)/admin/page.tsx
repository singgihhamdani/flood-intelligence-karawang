import { ModulePlaceholder } from "@/components/layout/module-placeholder";

export default function AdminPage() {
  return (
    <ModulePlaceholder
      title="Administrasi Pengguna & Audit"
      description="Manajemen akun, role RBAC, dan penelusuran jejak audit sistem."
      phaseLabel="MVP (Phase 2 penuh)"
      tier="mvp"
      explanation="Pada prototype, autentikasi minimal (login, sesi HttpOnly, 3 role admin/analyst/viewer, pembuatan akun via CLI) disiapkan di P2, sementara antarmuka manajemen pengguna lengkap dan penampil audit ditunda ke MVP (ADR-036)."
      requiredData="Migrasi identitas P2 (users, roles, user_roles, user_sessions, audit_logs)."
    />
  );
}
