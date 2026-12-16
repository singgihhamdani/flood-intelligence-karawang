"use client";

import { useState, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";

import { AppSidebar } from "@/components/layout/app-sidebar";
import { AppTopbar } from "@/components/layout/app-topbar";
import { AreaCommandPalette } from "@/components/layout/area-command-palette";
import { publicEnv } from "@/lib/config/env";

export function AppShell({ children }: { children: ReactNode }) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-background">
      {publicEnv.NEXT_PUBLIC_PROTOTYPE_MODE && (
        <div
          role="banner"
          className="flex shrink-0 items-center justify-between gap-2 border-b border-warning/30 bg-warning/10 px-3 py-1 text-[11px] text-foreground"
        >
          <div className="flex min-w-0 items-center gap-1.5">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
            <span className="truncate">
              <strong>Prototype — data non-resmi:</strong> Pilot Kabupaten Karawang · bukan
              peringatan dini resmi, tanpa angka kedalaman/prediksi.
            </span>
          </div>
          <span className="hidden shrink-0 text-[10px] font-medium text-muted-foreground sm:inline">
            Tahap P1 · Shell &amp; Map Explorer
          </span>
        </div>
      )}

      <div className="flex min-h-0 flex-1 overflow-hidden">
        <AppSidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />

        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <AppTopbar
            onOpenMobileMenu={() => setMobileMenuOpen(true)}
            onOpenCommandPalette={() => setCommandOpen(true)}
          />
          <main className="min-h-0 flex-1 overflow-y-auto bg-surface">{children}</main>
        </div>
      </div>

      <AreaCommandPalette open={commandOpen} onOpenChange={setCommandOpen} />
    </div>
  );
}
