"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChevronDown,
  ChevronRight,
  Droplets,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from "lucide-react";

import { LATER_NAV_ITEMS, PROTOTYPE_NAV_ITEMS, type NavItem } from "@/components/layout/nav-config";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface AppSidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function SidebarLink({
  item,
  active,
  collapsed,
  onNavigate,
}: {
  item: NavItem;
  active: boolean;
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      title={collapsed ? item.label : undefined}
      className={cn(
        "group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs transition-colors duration-150",
        active
          ? "bg-primary/[0.08] font-semibold text-primary"
          : item.tier === "prototype"
            ? "font-medium text-foreground/85 hover:bg-surface hover:text-foreground"
            : "font-medium text-muted-foreground hover:bg-surface hover:text-foreground",
        collapsed && "justify-center px-2",
      )}
    >
      <Icon
        className={cn(
          "h-4 w-4 shrink-0",
          active ? "text-primary" : "text-muted-foreground group-hover:text-foreground",
        )}
        aria-hidden="true"
      />
      {!collapsed && <span className="truncate">{item.label}</span>}
      {!collapsed && item.badgeText && (
        <span className="ml-auto text-[10px] font-normal text-muted-foreground/80">
          {item.badgeText}
        </span>
      )}
    </Link>
  );
}

export function AppSidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: AppSidebarProps) {
  const pathname = usePathname();
  const isOnLaterRoute = LATER_NAV_ITEMS.some(
    (item) => pathname === item.href || pathname.startsWith(`${item.href}/`),
  );
  const [laterOpenOverride, setLaterOpenOverride] = useState<boolean | null>(null);
  const laterExpanded = laterOpenOverride ?? isOnLaterRoute;

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onCloseMobile();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen, onCloseMobile]);

  const content = (isMobile: boolean) => {
    const isCompact = collapsed && !isMobile;

    return (
      <div
        className={cn(
          "flex h-full flex-col border-r border-border/75 transition-colors duration-150",
          isCompact ? "bg-surface/80" : "bg-background",
        )}
      >
        <div
          className={cn(
            "flex h-12 shrink-0 items-center justify-between border-b border-border/60 px-3",
            isCompact && "justify-center px-2",
          )}
        >
          <Link
            href="/overview"
            onClick={isMobile ? onCloseMobile : undefined}
            className="flex min-w-0 items-center gap-2 font-semibold text-foreground"
            title="Flood Intelligence Platform — Kabupaten Karawang"
          >
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground">
              <Droplets className="h-4 w-4" aria-hidden="true" />
            </span>
            {!isCompact && (
              <div className="min-w-0 leading-tight">
                <div className="truncate text-xs font-semibold">Flood Intelligence</div>
                <div className="truncate text-[10px] font-normal text-muted-foreground">
                  Kabupaten Karawang
                </div>
              </div>
            )}
          </Link>

          {isMobile ? (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-7 w-7"
              onClick={onCloseMobile}
              aria-label="Tutup navigasi"
            >
              <X className="h-4 w-4" />
            </Button>
          ) : (
            !isCompact && (
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-7 w-7 text-muted-foreground"
                onClick={onToggleCollapse}
                aria-label="Ciutkan sidebar"
                title="Ciutkan sidebar"
              >
                <PanelLeftClose className="h-4 w-4" />
              </Button>
            )
          )}
        </div>

        <nav aria-label="Navigasi utama" className="flex-1 space-y-3 overflow-y-auto px-2 py-3">
          <div className="space-y-0.5">
            {!isCompact && (
              <p className="px-2.5 pb-1 text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
                Prototype
              </p>
            )}
            {PROTOTYPE_NAV_ITEMS.map((item) => (
              <SidebarLink
                key={item.href}
                item={item}
                active={pathname === item.href || pathname.startsWith(`${item.href}/`)}
                collapsed={isCompact}
                onNavigate={isMobile ? onCloseMobile : undefined}
              />
            ))}
          </div>

          {isCompact && isOnLaterRoute && (
            <div className="border-t border-border/80 pt-2.5">
              <div className="space-y-0.5">
                {LATER_NAV_ITEMS.filter(
                  (item) => pathname === item.href || pathname.startsWith(`${item.href}/`),
                ).map((item) => (
                  <SidebarLink
                    key={item.href}
                    item={item}
                    active
                    collapsed
                    onNavigate={isMobile ? onCloseMobile : undefined}
                  />
                ))}
              </div>
            </div>
          )}
        </nav>

        {!isCompact && (
          <div className="shrink-0 border-t border-border/70 bg-surface/40 px-2 py-2">
            <button
              type="button"
              onClick={() => setLaterOpenOverride(!laterExpanded)}
              aria-expanded={laterExpanded}
              title="Daftar modul lanjutan yang aktif pada tahap integrasi data operasional (BBWS/PJT II/BMKG)."
              className="flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-[11px] font-medium text-muted-foreground transition-colors hover:bg-muted/70 hover:text-foreground"
            >
              <span className="truncate">Peta Jalan Tahap 2 ({LATER_NAV_ITEMS.length})</span>
              {laterExpanded ? (
                <ChevronDown className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              ) : (
                <ChevronRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              )}
            </button>
            {laterExpanded && (
              <div className="mt-1 space-y-0.5">
                <p className="px-2.5 pb-1 text-[10px] leading-snug text-muted-foreground/85">
                  Aktif pada tahap produksi setelah integrasi data BBWS/PJT II.
                </p>
                {LATER_NAV_ITEMS.map((item) => (
                  <SidebarLink
                    key={item.href}
                    item={item}
                    active={pathname === item.href || pathname.startsWith(`${item.href}/`)}
                    collapsed={false}
                    onNavigate={isMobile ? onCloseMobile : undefined}
                  />
                ))}
              </div>
            )}
          </div>
        )}

        {!isMobile && isCompact && (
          <div className="flex justify-center border-t border-border p-2">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-7 w-7 text-muted-foreground"
              onClick={onToggleCollapse}
              aria-label="Bentangkan sidebar"
              title="Bentangkan sidebar"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </Button>
          </div>
        )}
      </div>
    );
  };

  return (
    <>
      <aside
        className={cn(
          "hidden shrink-0 transition-[width] duration-200 ease-out md:block",
          collapsed ? "w-14" : "w-56",
        )}
      >
        {content(false)}
      </aside>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex md:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Menu navigasi mobile"
        >
          <div
            className="fixed inset-0 bg-foreground/30 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[85vw]">{content(true)}</aside>
        </div>
      )}
    </>
  );
}
