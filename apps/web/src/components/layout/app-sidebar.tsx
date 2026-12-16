"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Droplets, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";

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
      title={collapsed ? item.label : undefined}
      className={cn(
        "group flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors",
        active
          ? "bg-accent text-accent-foreground"
          : item.tier === "prototype"
            ? "text-foreground hover:bg-muted"
            : "text-muted-foreground hover:bg-muted hover:text-foreground",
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
        <span className="ml-auto rounded border border-border bg-background px-1.5 py-0.5 text-[10px] font-normal text-muted-foreground">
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

  const content = (isMobile: boolean) => (
    <div className="flex h-full flex-col border-r border-border bg-surface">
      <div
        className={cn(
          "flex h-12 shrink-0 items-center justify-between border-b border-border px-3",
          collapsed && !isMobile && "justify-center px-2",
        )}
      >
        <Link
          href="/overview"
          onClick={isMobile ? onCloseMobile : undefined}
          className="flex min-w-0 items-center gap-2 font-semibold text-foreground"
        >
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Droplets className="h-4 w-4" aria-hidden="true" />
          </span>
          {(!collapsed || isMobile) && (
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
          !collapsed && (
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

      <nav aria-label="Navigasi utama" className="flex-1 space-y-4 overflow-y-auto px-2 py-3">
        <div className="space-y-0.5">
          {(!collapsed || isMobile) && (
            <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
              Prototype Aktif
            </p>
          )}
          {PROTOTYPE_NAV_ITEMS.map((item) => (
            <SidebarLink
              key={item.href}
              item={item}
              active={pathname === item.href || pathname.startsWith(`${item.href}/`)}
              collapsed={collapsed && !isMobile}
              onNavigate={isMobile ? onCloseMobile : undefined}
            />
          ))}
        </div>

        <div className="space-y-0.5 border-t border-border pt-3">
          {(!collapsed || isMobile) && (
            <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
              Coming Later (MVP / Fase 5)
            </p>
          )}
          {LATER_NAV_ITEMS.map((item) => (
            <SidebarLink
              key={item.href}
              item={item}
              active={pathname === item.href || pathname.startsWith(`${item.href}/`)}
              collapsed={collapsed && !isMobile}
              onNavigate={isMobile ? onCloseMobile : undefined}
            />
          ))}
        </div>
      </nav>

      {!isMobile && collapsed && (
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

  return (
    <>
      <aside
        className={cn(
          "hidden shrink-0 transition-[width] duration-150 md:block",
          collapsed ? "w-14" : "w-56",
        )}
      >
        {content(false)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden" role="dialog" aria-modal="true">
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
