"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import { Compass, Database, MapPin, Search, X } from "lucide-react";

import { ALL_NAV_ITEMS } from "@/components/layout/nav-config";
import { useCurrentRegion } from "@/lib/api/queries";
import { useMapStore, type CameraPresetId } from "@/stores/map-store";

interface AreaCommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

interface QuickExtentItem {
  id: string;
  label: string;
  subtitle: string;
  preset: CameraPresetId;
  bbox: [number, number, number, number];
}

export function AreaCommandPalette({ open, onOpenChange }: AreaCommandPaletteProps) {
  const router = useRouter();
  const { data: region } = useCurrentRegion();
  const requestView = useMapStore((s) => s.requestView);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        onOpenChange(!open);
      } else if (event.key === "Escape" && open) {
        onOpenChange(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onOpenChange]);

  if (!open) {
    return null;
  }

  const karawangBbox: [number, number, number, number] = region?.default_view.bbox ?? [
    107.08, -6.6, 107.65, -5.93,
  ];
  const hydroBbox: [number, number, number, number] = region?.hydro_view.bbox ?? [
    106.95, -7.25, 107.95, -5.85,
  ];

  const quickExtents: QuickExtentItem[] = [
    {
      id: "extent-karawang",
      label: "Kabupaten Karawang (wilayah administratif)",
      subtitle: region?.default_view.is_approximate
        ? "Bbox perkiraan sementara · EPSG:32748"
        : "Batas resmi / terimpor",
      preset: "karawang",
      bbox: karawangBbox,
    },
    {
      id: "extent-citarum",
      label: "Seluruh DAS Citarum & DAS lokal",
      subtitle: "Cakupan hidrologis hulu Bandung hingga muara Karawang (perkiraan)",
      preset: "citarum",
      bbox: hydroBbox,
    },
    {
      id: "extent-north-coast",
      label: "Pesisir Utara Karawang (Muara Citarum – Cilamaya)",
      subtitle: "Fokus dataran rendah pesisir & area tambak",
      preset: "karawang",
      bbox: [107.08, -6.22, 107.62, -5.92],
    },
    {
      id: "extent-citarum-corridor",
      label: "Koridor Citarum Hilir & Cibeet (Telukjambe – Karawang Barat)",
      subtitle: "Fokus koridor pertemuan Citarum–Cibeet",
      preset: "karawang",
      bbox: [107.18, -6.45, 107.42, -6.2],
    },
  ];

  const handleSelectNav = (href: string) => {
    onOpenChange(false);
    router.push(href);
  };

  const handleSelectExtent = (item: QuickExtentItem) => {
    requestView({ bbox: item.bbox, label: item.label }, item.preset);
    onOpenChange(false);
    router.push("/map");
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-foreground/35 px-4 pt-[12vh] backdrop-blur-[1px]"
      onClick={() => onOpenChange(false)}
      role="dialog"
      aria-modal="true"
      aria-label="Pencarian cepat wilayah dan halaman"
    >
      <div
        className="w-full max-w-lg overflow-hidden rounded-lg border border-border bg-background shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <Command label="Pencarian cepat" className="flex flex-col">
          <div className="flex items-center border-b border-border px-3">
            <Search className="mr-2 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <Command.Input
              autoFocus
              placeholder="Cari halaman, fokus peta, atau wilayah..."
              className="flex h-11 w-full bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
            />
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              className="rounded p-1 text-muted-foreground hover:bg-surface hover:text-foreground"
              aria-label="Tutup pencarian"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <Command.List className="max-h-80 overflow-y-auto p-2">
            <Command.Empty className="py-6 text-center text-xs text-muted-foreground">
              Tidak ada hasil cocok.
            </Command.Empty>

            <Command.Group
              heading="Fokus Peta & Cakupan Wilayah"
              className="px-1 py-1 text-[11px] font-medium text-muted-foreground"
            >
              {quickExtents.map((item) => (
                <Command.Item
                  key={item.id}
                  value={`${item.label} ${item.subtitle}`}
                  onSelect={() => handleSelectExtent(item)}
                  className="mt-0.5 flex cursor-pointer items-start gap-2.5 rounded-md px-2.5 py-2 text-xs text-foreground aria-selected:bg-accent aria-selected:text-accent-foreground"
                >
                  <Compass
                    className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <div className="min-w-0">
                    <div className="font-medium">{item.label}</div>
                    <div className="truncate text-[11px] text-muted-foreground">
                      {item.subtitle}
                    </div>
                  </div>
                </Command.Item>
              ))}
            </Command.Group>

            <Command.Group
              heading="Navigasi Halaman"
              className="mt-2 border-t border-border px-1 pt-2 text-[11px] font-medium text-muted-foreground"
            >
              {ALL_NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <Command.Item
                    key={item.href}
                    value={`${item.label} ${item.href}`}
                    onSelect={() => handleSelectNav(item.href)}
                    className="mt-0.5 flex cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-2 text-xs text-foreground aria-selected:bg-accent aria-selected:text-accent-foreground"
                  >
                    <Icon
                      className="h-3.5 w-3.5 shrink-0 text-muted-foreground"
                      aria-hidden="true"
                    />
                    <span>{item.label}</span>
                    {item.badgeText && (
                      <span className="ml-auto rounded border border-border bg-surface px-1.5 py-0.5 text-[10px] text-muted-foreground">
                        {item.badgeText}
                      </span>
                    )}
                  </Command.Item>
                );
              })}
            </Command.Group>

            <div className="mt-2 flex items-start gap-2 rounded-md border border-border bg-surface p-2.5 text-[11px] text-muted-foreground">
              <Database className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
              <div>
                <span className="font-medium text-foreground">
                  Pencarian kecamatan &amp; desa belum aktif (P1):
                </span>{" "}
                indeks 30 kecamatan &amp; 309 desa/kelurahan akan terhubung otomatis setelah impor
                PD-01 ke PostGIS pada tahap P2.
              </div>
            </div>
          </Command.List>

          <div className="flex items-center justify-between border-t border-border bg-surface px-3 py-1.5 text-[10px] text-muted-foreground">
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3 w-3" aria-hidden="true" />
              Wilayah aktif: {region?.name ?? "Kabupaten Karawang"}
            </span>
            <span>ESC untuk menutup</span>
          </div>
        </Command>
      </div>
    </div>
  );
}
