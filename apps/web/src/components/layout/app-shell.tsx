"use client";

import { useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";

import { AppSidebar } from "@/components/layout/app-sidebar";
import { AppTopbar } from "@/components/layout/app-topbar";
import { AreaCommandPalette } from "@/components/layout/area-command-palette";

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

  const routeKey = isMapRoute ? "map" : "page";
  const sidebarCollapsed =
    sidebarOverride?.routeKey === routeKey ? sidebarOverride.collapsed : isMapRoute;

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-background">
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
          <main className="min-h-0 flex-1 overflow-y-auto bg-surface">{children}</main>
        </div>
      </div>

      <AreaCommandPalette open={commandOpen} onOpenChange={setCommandOpen} />
    </div>
  );
}
