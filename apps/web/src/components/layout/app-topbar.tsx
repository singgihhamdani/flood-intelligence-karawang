"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { LogIn, LogOut, MapPin, Menu, Search, User as UserIcon } from "lucide-react";

import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import {
  useCurrentRegion,
  useCurrentUser,
  useLogoutMutation,
  useOverview,
} from "@/lib/api/queries";

interface AppTopbarProps {
  onOpenMobileMenu: () => void;
  onOpenCommandPalette: () => void;
}

export function AppTopbar({ onOpenMobileMenu, onOpenCommandPalette }: AppTopbarProps) {
  const [userMenuOpen, setUserMenuOpen] = useState(false);

  const { data: region } = useCurrentRegion();
  const { data: overview, isLoading: overviewLoading } = useOverview();
  const { data: currentUser } = useCurrentUser();
  const logoutMutation = useLogoutMutation();

  useEffect(() => {
    if (!userMenuOpen) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setUserMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [userMenuOpen]);

  const freshnessStatus = overviewLoading
    ? "processing"
    : (overview?.freshness.status ?? "unavailable");

  return (
    <header className="relative flex h-11 shrink-0 items-center justify-between gap-3 border-b border-border bg-background px-3 md:px-4">
      <div className="flex min-w-0 items-center gap-2">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-8 w-8 md:hidden"
          onClick={onOpenMobileMenu}
          aria-label="Buka menu navigasi"
        >
          <Menu className="h-4 w-4" />
        </Button>

        <button
          type="button"
          onClick={onOpenCommandPalette}
          className="flex h-8 w-52 items-center justify-between gap-2 rounded-md border border-border bg-surface/80 px-2.5 text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:bg-surface hover:text-foreground sm:w-68"
        >
          <span className="inline-flex items-center gap-2 truncate">
            <Search className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="truncate">Cari wilayah atau halaman...</span>
          </span>
          <kbd className="hidden rounded border border-border bg-background px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground sm:inline">
            Ctrl K
          </kbd>
        </button>
      </div>

      <div className="flex items-center gap-2">
        <div
          className="hidden items-center gap-1.5 text-xs text-muted-foreground lg:flex"
          title={`CRS metrik EPSG:${region?.metric_epsg ?? 32748} · Zona waktu ${region?.timezone ?? "Asia/Jakarta"}`}
        >
          <MapPin className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span className="font-medium text-foreground">
            {region?.name ?? "Kabupaten Karawang"}
          </span>
          <span className="tabular-nums">· WIB</span>
        </div>

        <Link
          href="/data"
          aria-live="polite"
          title={overview?.freshness.note ?? "Status ketersediaan data di database"}
        >
          <StatusBadge
            status={freshnessStatus}
            domain="dataset"
            className="tabular-nums"
            labelOverride={
              overviewLoading
                ? "Memeriksa"
                : overview
                  ? `${overview.freshness.available_datasets}/${overview.freshness.total_planned_datasets} dataset`
                  : "Offline"
            }
          />
        </Link>

        {currentUser ? (
          <div className="relative">
            <button
              type="button"
              onClick={() => setUserMenuOpen((prev) => !prev)}
              aria-expanded={userMenuOpen}
              aria-haspopup="menu"
              className="inline-flex h-7 items-center gap-1.5 rounded-md border border-border bg-surface px-2 text-xs font-medium text-foreground transition-colors hover:bg-muted"
            >
              <UserIcon className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span className="hidden max-w-28 truncate sm:inline">{currentUser.full_name}</span>
              <span className="rounded bg-primary/10 px-1 py-0.5 text-[10px] font-semibold uppercase text-primary">
                {currentUser.roles[0] ?? "user"}
              </span>
            </button>

            {userMenuOpen && (
              <>
                <div
                  className="fixed inset-0 z-30"
                  onClick={() => setUserMenuOpen(false)}
                  aria-hidden="true"
                />
                <div
                  role="menu"
                  aria-label="Menu akun pengguna"
                  className="absolute right-0 top-9 z-40 w-56 rounded-lg border border-border bg-background p-3 text-xs shadow-lg"
                >
                  <div className="border-b border-border pb-2">
                    <div className="font-semibold text-foreground">{currentUser.full_name}</div>
                    <div className="truncate text-[11px] text-muted-foreground">
                      {currentUser.email}
                    </div>
                  </div>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setUserMenuOpen(false);
                      void logoutMutation.mutateAsync();
                    }}
                    className="mt-2 flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs font-medium text-danger hover:bg-danger/10"
                  >
                    <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                    Keluar
                  </button>
                </div>
              </>
            )}
          </div>
        ) : (
          <Link
            href="/login"
            className="inline-flex h-7 items-center gap-1 rounded-md border border-border bg-background px-2.5 text-xs font-medium text-foreground transition-colors hover:bg-surface"
          >
            <LogIn className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
            <span>Masuk</span>
          </Link>
        )}
      </div>
    </header>
  );
}
