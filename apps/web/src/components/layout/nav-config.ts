import {
  AlertTriangle,
  Bell,
  Box,
  CloudRain,
  Database,
  Flame,
  History,
  LayoutDashboard,
  Map,
  Satellite,
  Settings,
  ShieldAlert,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  tier: "prototype" | "mvp" | "phase5";
  badgeText?: string;
}

export const PROTOTYPE_NAV_ITEMS: readonly NavItem[] = [
  { href: "/overview", label: "Overview", icon: LayoutDashboard, tier: "prototype" },
  { href: "/map", label: "Map Explorer", icon: Map, tier: "prototype" },
  { href: "/hotspots", label: "Titik Rawan Genangan", icon: Flame, tier: "prototype" },
  { href: "/rainfall", label: "Curah Hujan", icon: CloudRain, tier: "prototype" },
  { href: "/data", label: "Katalog Data", icon: Database, tier: "prototype" },
];

export const LATER_NAV_ITEMS: readonly NavItem[] = [
  {
    href: "/scenarios",
    label: "3D Scenario Viewer",
    icon: Box,
    tier: "mvp",
    badgeText: "MVP",
  },
  {
    href: "/flood-detection",
    label: "Deteksi Satelit",
    icon: Satellite,
    tier: "mvp",
    badgeText: "MVP",
  },
  {
    href: "/flood-history",
    label: "Histori Kejadian",
    icon: History,
    tier: "mvp",
    badgeText: "MVP",
  },
  {
    href: "/risk",
    label: "Risiko & Paparan",
    icon: ShieldAlert,
    tier: "mvp",
    badgeText: "MVP",
  },
  {
    href: "/forecasting",
    label: "Forecasting",
    icon: TrendingUp,
    tier: "phase5",
    badgeText: "Nanti",
  },
  {
    href: "/early-warning",
    label: "Early Warning",
    icon: Bell,
    tier: "phase5",
    badgeText: "Nanti",
  },
  {
    href: "/admin",
    label: "Administrasi",
    icon: Settings,
    tier: "mvp",
    badgeText: "MVP",
  },
];

export const ALL_NAV_ITEMS: readonly NavItem[] = [...PROTOTYPE_NAV_ITEMS, ...LATER_NAV_ITEMS];

export const PROTOTYPE_BANNER_ICON = AlertTriangle;
