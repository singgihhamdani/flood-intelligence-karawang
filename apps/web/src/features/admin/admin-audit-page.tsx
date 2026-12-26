"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  FileClock,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  ShieldAlert,
  Users,
  X,
} from "lucide-react";

import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { ApiProblemError } from "@/lib/api/client";
import {
  useAuditLogs,
  useCreateUser,
  useCurrentUser,
  useUpdateUser,
  useUsers,
} from "@/lib/api/queries";
import type { UserSummaryItem } from "@/lib/api/types";
import { formatNumberId, formatWibDateTime } from "@/lib/format";

const PAGE_SIZE = 50;

const ROLE_OPTIONS = [
  { code: "admin", label: "Admin (penuh + pengguna & audit)" },
  { code: "analyst", label: "Analyst (data, fasilitas, kejadian, review)" },
  { code: "operator", label: "Operator (kejadian banjir & review hotspot)" },
  { code: "viewer", label: "Viewer (hanya baca)" },
] as const;

const ACTION_OPTIONS = [
  { value: "", label: "Semua aksi" },
  { value: "user.created", label: "Tambah pengguna" },
  { value: "user.updated", label: "Edit pengguna / peran" },
  { value: "data.export", label: "Ekspor data (CSV/GeoJSON)" },
  { value: "facility.create", label: "Tambah fasilitas" },
  { value: "facility.update", label: "Edit fasilitas" },
  { value: "facility.verify", label: "Verifikasi fasilitas" },
  { value: "facility.bulk_verify", label: "Verifikasi massal fasilitas" },
  { value: "facility.deactivate", label: "Nonaktifkan fasilitas" },
  { value: "flood_event.create", label: "Tambah kejadian banjir" },
  { value: "flood_event.update", label: "Edit kejadian banjir" },
  { value: "flood_event.verify", label: "Verifikasi kejadian banjir" },
  { value: "flood_event.delete", label: "Hapus kejadian banjir" },
  { value: "hotspot.review", label: "Review titik rawan" },
  { value: "auth.login", label: "Login pengguna" },
  { value: "auth.logout", label: "Logout pengguna" },
];

const ENTITY_OPTIONS = [
  { value: "", label: "Semua entitas" },
  { value: "user", label: "Pengguna" },
  { value: "critical_facility", label: "Fasilitas Penting" },
  { value: "flood_event", label: "Kejadian Banjir" },
  { value: "inundation_hotspot", label: "Titik Rawan Genangan" },
  { value: "user_session", label: "Sesi Login" },
];

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiProblemError) {
    return err.problem.detail || err.message;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

interface UserModalProps {
  initial: UserSummaryItem | null;
  currentUserId: string;
  onClose: () => void;
  onSaved: (message: string) => void;
}

function UserFormModal({ initial, currentUserId, onClose, onSaved }: UserModalProps) {
  const createMutation = useCreateUser();
  const updateMutation = useUpdateUser();
  const isEdit = initial !== null;
  const isSelf = initial?.id === currentUserId;

  const [email, setEmail] = useState(initial?.email ?? "");
  const [fullName, setFullName] = useState(initial?.full_name ?? "");
  const [password, setPassword] = useState("");
  const [selectedRoles, setSelectedRoles] = useState<string[]>(initial?.roles ?? ["analyst"]);
  const [isActive, setIsActive] = useState<boolean>(initial?.is_active ?? true);
  const [errorText, setErrorText] = useState<string | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const isBusy = createMutation.isPending || updateMutation.isPending;

  const toggleRole = (code: string) => {
    setSelectedRoles((prev) =>
      prev.includes(code) ? prev.filter((r) => r !== code) : [...prev, code],
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedRoles.length === 0) {
      setErrorText("Minimal satu peran harus dipilih.");
      return;
    }
    if (!isEdit && password.length < 8) {
      setErrorText("Kata sandi minimal 8 karakter.");
      return;
    }
    if (isEdit && password.length > 0 && password.length < 8) {
      setErrorText("Kata sandi baru minimal 8 karakter.");
      return;
    }

    setErrorText(null);
    try {
      if (isEdit && initial) {
        await updateMutation.mutateAsync({
          id: initial.id,
          payload: {
            full_name: fullName.trim(),
            roles: selectedRoles,
            is_active: isActive,
            ...(password.trim() ? { password } : {}),
          },
        });
        onSaved(`Pengguna "${fullName.trim()}" berhasil diperbarui.`);
      } else {
        await createMutation.mutateAsync({
          email: email.trim().toLowerCase(),
          full_name: fullName.trim(),
          password,
          roles: selectedRoles,
        });
        onSaved(`Pengguna baru "${email.trim().toLowerCase()}" berhasil dibuat.`);
      }
      onClose();
    } catch (err) {
      setErrorText(getErrorMessage(err, "Gagal menyimpan data pengguna."));
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="user-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isBusy) {
          onClose();
        }
      }}
    >
      <div className="w-full max-w-md rounded-xl border border-border bg-background p-5 shadow-lg">
        <div className="flex items-start justify-between gap-2 border-b border-border/70 pb-3">
          <div>
            <h2 id="user-modal-title" className="text-base font-semibold text-foreground">
              {isEdit ? "Edit Pengguna & Peran" : "Tambah Pengguna Baru"}
            </h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Kata sandi di-hash menggunakan Argon2id dan tercatat di jejak audit.
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={onClose}
            disabled={isBusy}
            aria-label="Tutup dialog"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-3 text-xs">
          <div className="space-y-1">
            <label htmlFor="user-email" className="block font-medium text-foreground">
              Email
            </label>
            <input
              id="user-email"
              type="email"
              required
              disabled={isEdit}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="petugas@karawang.go.id"
              className="h-9 w-full rounded-md border border-border bg-background px-3 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20 disabled:cursor-not-allowed disabled:bg-surface disabled:text-muted-foreground"
            />
          </div>

          <div className="space-y-1">
            <label htmlFor="user-name" className="block font-medium text-foreground">
              Nama Lengkap
            </label>
            <input
              id="user-name"
              type="text"
              required
              minLength={2}
              maxLength={160}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Nama petugas BPBD / OPD"
              className="h-9 w-full rounded-md border border-border bg-background px-3 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>

          <div className="space-y-1">
            <label htmlFor="user-password" className="block font-medium text-foreground">
              {isEdit ? "Reset Kata Sandi (opsional, min. 8 karakter)" : "Kata Sandi (min. 8 karakter)"}
            </label>
            <input
              id="user-password"
              type="password"
              required={!isEdit}
              minLength={isEdit ? 0 : 8}
              maxLength={256}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={isEdit ? "Biarkan kosong jika tidak diubah" : "Minimal 8 karakter"}
              className="h-9 w-full rounded-md border border-border bg-background px-3 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>

          <fieldset className="space-y-1.5">
            <legend className="font-medium text-foreground">Peran RBAC</legend>
            <div className="space-y-1.5 rounded-md border border-border/80 bg-surface/40 p-2.5">
              {ROLE_OPTIONS.map((role) => {
                const disabled = isSelf && role.code === "admin";
                return (
                  <label
                    key={role.code}
                    className={`flex items-center gap-2 text-xs ${
                      disabled ? "cursor-not-allowed opacity-70" : "cursor-pointer"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={selectedRoles.includes(role.code)}
                      disabled={disabled}
                      onChange={() => toggleRole(role.code)}
                      className="h-3.5 w-3.5 accent-primary"
                    />
                    <span className="text-foreground">{role.label}</span>
                  </label>
                );
              })}
            </div>
          </fieldset>

          {isEdit && (
            <label
              className={`inline-flex items-center gap-2 text-xs ${
                isSelf ? "cursor-not-allowed opacity-70" : "cursor-pointer"
              }`}
            >
              <input
                type="checkbox"
                checked={isActive}
                disabled={isSelf}
                onChange={(e) => setIsActive(e.target.checked)}
                className="h-3.5 w-3.5 accent-primary"
              />
              <span className="text-foreground">Akun aktif (nonaktifkan untuk mencabut sesi)</span>
            </label>
          )}

          {errorText && (
            <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {errorText}
            </p>
          )}

          <div className="flex items-center justify-end gap-2 border-t border-border/70 pt-3">
            <Button type="button" variant="outline" size="sm" onClick={onClose} disabled={isBusy}>
              Batal
            </Button>
            <Button type="submit" size="sm" disabled={isBusy}>
              {isBusy && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
              {isEdit ? "Simpan Perubahan" : "Buat Pengguna"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function AdminAuditPageView() {
  const { data: user, isLoading: userLoading } = useCurrentUser();
  const canViewAudit = Boolean(user?.permissions.includes("view_audit"));
  const canManageUsers = Boolean(user?.permissions.includes("manage_users"));

  const [activeTab, setActiveTab] = useState<"users" | "audit">("users");
  const [actionFilter, setActionFilter] = useState("");
  const [entityFilter, setEntityFilter] = useState("");
  const [page, setPage] = useState(0);
  const [userModal, setUserModal] = useState<{ open: boolean; item: UserSummaryItem | null }>({
    open: false,
    item: null,
  });
  const [banner, setBanner] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const usersQuery = useUsers(canManageUsers);
  const updateUserMutation = useUpdateUser();

  const auditQuery = useAuditLogs({
    action: actionFilter || undefined,
    entity_type: entityFilter || undefined,
    limit: PAGE_SIZE,
    offset: page * PAGE_SIZE,
    enabled: canViewAudit,
  });

  const userItems = usersQuery.data?.data ?? [];
  const auditItems = auditQuery.data?.data ?? [];
  const auditTotal = auditQuery.data?.meta.total ?? 0;
  const auditTotalPages = Math.max(1, Math.ceil(auditTotal / PAGE_SIZE));

  const handleToggleActive = async (target: UserSummaryItem) => {
    setBanner(null);
    try {
      await updateUserMutation.mutateAsync({
        id: target.id,
        payload: { is_active: !target.is_active },
      });
      setBanner({
        kind: "ok",
        text: `Akun "${target.email}" berhasil ${target.is_active ? "dinonaktifkan" : "diaktifkan kembali"}.`,
      });
    } catch (err) {
      setBanner({
        kind: "error",
        text: getErrorMessage(err, "Gagal mengubah status akun."),
      });
    }
  };

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-5 px-4 py-5 sm:px-6">
      <PageHeader
        title="Administrasi & Jejak Audit"
        description="Kelola akun pengguna, peran RBAC, dan telusuri riwayat perubahan data serta verifikasi sistem (append-only)."
        actions={
          canManageUsers || canViewAudit ? (
            <div className="flex items-center gap-2">
              {activeTab === "users" && canManageUsers && (
                <Button
                  type="button"
                  size="sm"
                  className="gap-1.5"
                  onClick={() => setUserModal({ open: true, item: null })}
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  <span>Tambah Pengguna</span>
                </Button>
              )}
              {activeTab === "audit" && canViewAudit && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="gap-1.5"
                  onClick={() => void auditQuery.refetch()}
                  disabled={auditQuery.isFetching}
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 ${auditQuery.isFetching ? "animate-spin" : ""}`}
                    aria-hidden="true"
                  />
                  <span>Muat Ulang</span>
                </Button>
              )}
            </div>
          ) : null
        }
      />

      {userLoading ? (
        <DataStateBoundary
          state="loading"
          title="Memeriksa hak akses"
          description="Memverifikasi sesi dan peran akun Anda."
        />
      ) : !user ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-border bg-surface/60 p-5 text-sm">
          <div className="inline-flex items-center gap-2 font-semibold text-foreground">
            <ShieldAlert className="h-4 w-4 text-warning" aria-hidden="true" />
            <span>Akses terbatas untuk Admin</span>
          </div>
          <p className="text-xs text-muted-foreground">
            Masuk dengan akun berperan <strong>Admin</strong> untuk mengelola pengguna dan menelusuri
            jejak audit sistem.
          </p>
          <Button asChild size="sm">
            <Link href="/login">Masuk sebagai Admin</Link>
          </Button>
        </div>
      ) : !canViewAudit && !canManageUsers ? (
        <div className="flex flex-col items-start gap-2 rounded-lg border border-border bg-surface/60 p-5 text-sm">
          <div className="inline-flex items-center gap-2 font-semibold text-foreground">
            <ShieldAlert className="h-4 w-4 text-warning" aria-hidden="true" />
            <span>Izin tidak mencukupi</span>
          </div>
          <p className="text-xs text-muted-foreground">
            Akun Anda ({user.email}) tidak memiliki izin administrasi. Halaman ini hanya dapat
            dibuka oleh peran <strong>Admin</strong>.
          </p>
        </div>
      ) : (
        <>
          <div className="flex items-center gap-1 border-b border-border" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "users"}
              onClick={() => setActiveTab("users")}
              className={`inline-flex cursor-pointer items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-medium transition-colors ${
                activeTab === "users"
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              }`}
            >
              <Users className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Manajemen Pengguna ({userItems.length})</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "audit"}
              onClick={() => setActiveTab("audit")}
              className={`inline-flex cursor-pointer items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-medium transition-colors ${
                activeTab === "audit"
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              }`}
            >
              <FileClock className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Jejak Audit ({formatNumberId(auditTotal)})</span>
            </button>
          </div>

          {banner && (
            <div
              role="status"
              aria-live="polite"
              className={`flex items-center justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs ${
                banner.kind === "error"
                  ? "border-destructive/30 bg-destructive/5 text-destructive"
                  : "border-success/30 bg-success/5 text-success"
              }`}
            >
              <span>{banner.text}</span>
              <button
                type="button"
                onClick={() => setBanner(null)}
                aria-label="Tutup pemberitahuan"
                className="cursor-pointer rounded p-0.5 hover:bg-background/60"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          )}

          {activeTab === "users" ? (
            usersQuery.isLoading ? (
              <DataStateBoundary
                state="loading"
                title="Memuat daftar pengguna"
                description="Mengambil akun dan peran RBAC dari basis data."
              />
            ) : usersQuery.isError ? (
              <DataStateBoundary
                state="error"
                title="Gagal memuat pengguna"
                description="Terjadi kendala saat membaca daftar pengguna."
                onRetry={() => void usersQuery.refetch()}
              />
            ) : (
              <div className="overflow-x-auto rounded-lg border border-border/80 bg-background">
                <table className="w-full min-w-[700px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border bg-surface/70 text-[11px] font-medium text-muted-foreground">
                      <th className="px-3.5 py-2.5">Pengguna</th>
                      <th className="px-3 py-2.5">Peran RBAC</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5">Login Terakhir</th>
                      <th className="px-3.5 py-2.5 text-right">Aksi</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {userItems.map((item) => {
                      const isSelf = item.id === user.id;
                      return (
                        <tr key={item.id} className="hover:bg-surface/40">
                          <td className="px-3.5 py-2.5 align-top">
                            <div className="font-medium text-foreground">
                              {item.full_name}
                              {isSelf && (
                                <span className="ml-1.5 rounded bg-primary/10 px-1.5 py-0.5 text-[10px] font-medium text-primary">
                                  Anda
                                </span>
                              )}
                            </div>
                            <div className="text-[11px] text-muted-foreground">{item.email}</div>
                          </td>
                          <td className="px-3 py-2.5 align-top">
                            <div className="flex flex-wrap gap-1">
                              {item.roles.map((r) => (
                                <span
                                  key={r}
                                  className="rounded border border-border/80 bg-surface px-1.5 py-0.5 font-mono text-[10.5px] font-medium text-foreground"
                                >
                                  {r}
                                </span>
                              ))}
                            </div>
                          </td>
                          <td className="px-3 py-2.5 align-top">
                            <span
                              className={`inline-block rounded-md px-2 py-0.5 text-[10.5px] font-medium ${
                                item.is_active
                                  ? "bg-success/10 text-success"
                                  : "bg-muted text-muted-foreground"
                              }`}
                            >
                              {item.is_active ? "Aktif" : "Nonaktif"}
                            </span>
                          </td>
                          <td className="whitespace-nowrap px-3 py-2.5 align-top text-muted-foreground tabular-nums">
                            {item.last_login_at ? formatWibDateTime(item.last_login_at) : "Belum pernah"}
                          </td>
                          <td className="whitespace-nowrap px-3.5 py-2.5 text-right align-top">
                            <div className="inline-flex items-center gap-1.5">
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                className="h-7 gap-1 px-2 text-[11px]"
                                onClick={() => setUserModal({ open: true, item })}
                              >
                                <Pencil className="h-3 w-3" aria-hidden="true" />
                                <span>Edit</span>
                              </Button>
                              {!isSelf && (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  className="h-7 px-2 text-[11px] text-muted-foreground hover:text-foreground"
                                  disabled={updateUserMutation.isPending}
                                  onClick={() => void handleToggleActive(item)}
                                >
                                  {item.is_active ? "Nonaktifkan" : "Aktifkan"}
                                </Button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )
          ) : (
            <>
              <div className="flex flex-wrap items-end gap-3 rounded-lg border border-border/80 bg-surface/50 p-3">
                <div className="w-56 space-y-1">
                  <label
                    htmlFor="audit-action"
                    className="block text-[11px] font-medium text-muted-foreground"
                  >
                    Jenis Aksi
                  </label>
                  <select
                    id="audit-action"
                    value={actionFilter}
                    onChange={(e) => {
                      setActionFilter(e.target.value);
                      setPage(0);
                    }}
                    className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
                  >
                    {ACTION_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="w-52 space-y-1">
                  <label
                    htmlFor="audit-entity"
                    className="block text-[11px] font-medium text-muted-foreground"
                  >
                    Entitas
                  </label>
                  <select
                    id="audit-entity"
                    value={entityFilter}
                    onChange={(e) => {
                      setEntityFilter(e.target.value);
                      setPage(0);
                    }}
                    className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
                  >
                    {ENTITY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="ml-auto text-right text-xs text-muted-foreground tabular-nums">
                  Total <strong className="text-foreground">{formatNumberId(auditTotal)}</strong>{" "}
                  catatan audit
                </div>
              </div>

              {auditQuery.isLoading ? (
                <DataStateBoundary
                  state="loading"
                  title="Memuat jejak audit"
                  description="Mengambil catatan audit terbaru dari PostgreSQL."
                />
              ) : auditQuery.isError ? (
                <DataStateBoundary
                  state="error"
                  title="Gagal memuat jejak audit"
                  description="Terjadi gangguan saat membaca log audit."
                  onRetry={() => void auditQuery.refetch()}
                />
              ) : auditItems.length === 0 ? (
                <DataStateBoundary
                  state="empty"
                  title="Belum ada catatan audit yang cocok"
                  description="Ubah filter aksi/entitas atau lakukan aktivitas verifikasi/edit untuk melihat log."
                />
              ) : (
                <>
                  <div className="overflow-x-auto rounded-lg border border-border/80 bg-background">
                    <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                      <thead>
                        <tr className="border-b border-border bg-surface/70 text-[11px] font-medium text-muted-foreground">
                          <th className="px-3.5 py-2.5">Waktu (WIB)</th>
                          <th className="px-3 py-2.5">Pelaku</th>
                          <th className="px-3 py-2.5">Aksi</th>
                          <th className="px-3 py-2.5">Entitas</th>
                          <th className="px-3.5 py-2.5">Detail Perubahan</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/70">
                        {auditItems.map((log) => (
                          <tr key={log.id} className="hover:bg-surface/40">
                            <td className="whitespace-nowrap px-3.5 py-2.5 align-top text-foreground tabular-nums">
                              {formatWibDateTime(log.occurred_at)}
                            </td>
                            <td className="px-3 py-2.5 align-top">
                              <div className="font-medium text-foreground">
                                {log.actor_name ?? log.actor_email ?? "Sistem"}
                              </div>
                              {log.actor_email && log.actor_name && (
                                <div className="text-[10.5px] text-muted-foreground">
                                  {log.actor_email}
                                </div>
                              )}
                              {log.ip_address && (
                                <div className="font-mono text-[10px] text-muted-foreground">
                                  {log.ip_address}
                                </div>
                              )}
                            </td>
                            <td className="whitespace-nowrap px-3 py-2.5 align-top">
                              <span className="rounded border border-border/80 bg-surface px-1.5 py-0.5 font-mono text-[10.5px] font-medium text-foreground">
                                {log.action}
                              </span>
                            </td>
                            <td className="px-3 py-2.5 align-top">
                              <div className="text-foreground">{log.entity_type}</div>
                              {log.entity_id && (
                                <div className="font-mono text-[10px] text-muted-foreground">
                                  {log.entity_id}
                                </div>
                              )}
                            </td>
                            <td className="max-w-md px-3.5 py-2.5 align-top">
                              {log.details && Object.keys(log.details).length > 0 ? (
                                <details className="rounded border border-border/60 bg-surface/40 px-2 py-1 text-[11px]">
                                  <summary className="cursor-pointer select-none font-medium text-muted-foreground hover:text-foreground">
                                    Lihat JSON ({Object.keys(log.details).length} field)
                                  </summary>
                                  <pre className="mt-1.5 max-h-48 overflow-auto whitespace-pre-wrap break-all font-mono text-[10px] text-foreground">
                                    {JSON.stringify(log.details, null, 2)}
                                  </pre>
                                </details>
                              ) : (
                                <span className="text-muted-foreground">-</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
                    <span className="tabular-nums">
                      Halaman <strong className="text-foreground">{page + 1}</strong> dari{" "}
                      <strong className="text-foreground">{auditTotalPages}</strong>
                    </span>
                    <div className="flex items-center gap-1.5">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-8 gap-1 px-2.5 text-xs"
                        disabled={page === 0}
                        onClick={() => setPage((p) => Math.max(0, p - 1))}
                      >
                        <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Sebelumnya</span>
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-8 gap-1 px-2.5 text-xs"
                        disabled={page + 1 >= auditTotalPages}
                        onClick={() => setPage((p) => Math.min(auditTotalPages - 1, p + 1))}
                      >
                        <span>Berikutnya</span>
                        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>
                </>
              )}
            </>
          )}
        </>
      )}

      {userModal.open && user && (
        <UserFormModal
          initial={userModal.item}
          currentUserId={user.id}
          onClose={() => setUserModal({ open: false, item: null })}
          onSaved={(msg) => setBanner({ kind: "ok", text: msg })}
        />
      )}
    </div>
  );
}
