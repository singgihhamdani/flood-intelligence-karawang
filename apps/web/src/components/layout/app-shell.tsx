"use client";

import { useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { AlertTriangle } from "lucide-react";

import { AppSidebar } from "@/components/layout/app-sidebar";
import { AppTopbar } from "@/components/layout/app-topbar";
import { AreaCommandPalette } from "@/components/layout/area-command-palette";
import { PrototypeLimitationsModal } from "@/components/layout/prototype-limitations-modal";
import { publicEnv } from "@/lib/config/env";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const isMapRoute = pathname === "/map" || pathname.startsWith("/map/");

  // Map-centric default: auto-collapse navigation to icon rail on /map to maximize canvas width.
  const [sidebarOverride, setSidebarOverride] = useState<{
    routeKey: string;
    collapsed: boolean;
  } | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [limitationsOpen, setLimitationsOpen] = useState(false);

  const routeKey = isMapRoute ? "map" : "page";
  const sidebarCollapsed =
    sidebarOverride?.routeKey === routeKey ? sidebarOverride.collapsed : isMapRoute;

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-background">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-[100] focus:rounded-md focus:bg-primary focus:px-3 focus:py-1.5 focus:text-xs font-semibold focus:text-primary-foreground focus:shadow-md"
      >
        Loncat ke konten utama
      </a>

      {publicEnv.NEXT_PUBLIC_PROTOTYPE_MODE && (
        <div
          role="status"
          aria-label="Banner status prototype"
          className="flex h-7 shrink-0 items-center justify-center gap-2 bg-slate-900 px-3 text-[11px] text-slate-300"
        >
          <AlertTriangle className="h-3 w-3 shrink-0 text-amber-400" aria-hidden="true" />
          <span className="truncate font-semibold text-white">Prototype — data non-resmi</span>
          <span className="hidden truncate text-slate-400 sm:inline">
            · Bukan peta resmi BPBD, bukan prediksi, dan bukan sistem peringatan dini
          </span>
          <button
            type="button"
            onClick={() => setLimitationsOpen(true)}
            className="shrink-0 font-medium text-sky-300 underline-offset-2 transition-colors hover:text-white hover:underline"
          >
            Keterbatasan
          </button>
        </div>
      )}

      <div className="flex min-h-0 flex-1 overflow-hidden">
        <AppSidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarOverride({ routeKey, collapsed: !sidebarCollapsed })}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />

        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <AppTopbar
            onOpenMobileMenu={() => setMobileMenuOpen(true)}
            onOpenCommandPalette={() => setCommandOpen(true)}
          />
          <main
            id="main-content"
            tabIndex={-1}
            className="min-h-0 flex-1 overflow-y-auto bg-surface outline-none"
          >
            {children}
          </main>
        </div>
      </div>

      <AreaCommandPalette open={commandOpen} onOpenChange={setCommandOpen} />
      <PrototypeLimitationsModal open={limitationsOpen} onClose={() => setLimitationsOpen(false)} />
    </div>
  );
}
