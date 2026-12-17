import { Link, useLocation } from "react-router";
import {
  BookOpen,
  Calculator,
  CalendarClock,
  ChevronDown,
  ChevronsLeft,
  ChevronsRight,
  Clock,
  Cpu,
  GitCompareArrows,
  HeartPulse,
  KeyRound,
  LayoutDashboard,
  LogOut,
  PlayCircle,
  Receipt,
  RefreshCw,
  GitMerge,
  Stethoscope,
} from "lucide-react";
import { useMemo, useState } from "react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { useAccountKind, useLogout, useMe } from "@/lib/hooks/use-auth";
import { canOpen } from "@/lib/auth/roles";
import type { AccountKind } from "@/lib/auth/storage";
import { useSidebar } from "./sidebar-context";
import { BrandMark } from "@/components/common/brand-mark";
import type { LucideIcon } from "lucide-react";

type NavItem = { href: string; label: string; icon: LucideIcon };
type NavGroup = { group: string; icon: LucideIcon; children: NavItem[] };
type NavEntry = NavItem | NavGroup;

function isGroup(entry: NavEntry): entry is NavGroup {
  return "group" in entry;
}

function matches(href: string, pathname: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * Which child of a group is the active one: the LONGEST matching href. A parent
 * route can be a prefix of its own sub-page (/hipertensi-report is a prefix of
 * /hipertensi-report/gap-tatalaksana), and a plain prefix test would light up
 * both. Returns null when the group holds nothing for this path.
 */
function activeChildHref(children: NavItem[], pathname: string): string | null {
  let best: string | null = null;
  for (const c of children) {
    if (matches(c.href, pathname) && (best === null || c.href.length > best.length))
      best = c.href;
  }
  return best;
}

const NAV: NavEntry[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/patients", label: "Pasien CKG", icon: HeartPulse },
  { href: "/puskesmas", label: "Puskesmas", icon: Stethoscope },
  // { href: "/users", label: "Users", icon: Users },
  {
    group: "LLM",
    icon: Cpu,
    children: [
      { href: "/llm-configs", label: "Konfigurasi LLM", icon: Cpu },
      { href: "/llm-logs", label: "Log LLM", icon: Receipt },
    ],
  },
  {
    group: "Referensi",
    icon: BookOpen,
    children: [{ href: "/calculator", label: "Kalkulator", icon: Calculator }],
  },
  {
    group: "Jobs",
    icon: PlayCircle,
    children: [
      { href: "/scrape-jobs", label: "Baca ASIK", icon: PlayCircle },
      { href: "/sync-jobs", label: "Progress Sync", icon: RefreshCw },
      { href: "/merge-with-ai", label: "Penggabungan Data", icon: GitMerge },
    ],
  },
  { href: "/merge-conflicts", label: "Analisis Konflik", icon: GitCompareArrows },
  { href: "/cron-runs", label: "Jadwal Harian", icon: Clock },
  { href: "/kredensial-asik", label: "Kredensial ASIK", icon: KeyRound },
  { href: "/jadwal-otomatis", label: "Jadwal Otomatis", icon: CalendarClock },
];

function initials(name: string | null | undefined): string {
  // Drop academic suffixes ("Rina Marlina, A.Md.Keb.") and title prefixes
  // ("dr.", "Hj."): initials come from the name itself.
  const parts = (name ?? "").split(",")[0].trim().split(/\s+/)
    .filter((w) => w && !w.endsWith("."));
  if (parts.length === 0) return "?";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

/** NAV narrowed to what `kind` may open (per `canOpen`); empty groups drop out. */
function navFor(kind: AccountKind): NavEntry[] {
  const out: NavEntry[] = [];
  for (const entry of NAV) {
    if (isGroup(entry)) {
      const children = entry.children.filter((c) => canOpen(kind, c.href));
      if (children.length > 0) out.push({ ...entry, children });
    } else if (canOpen(kind, entry.href)) {
      out.push(entry);
    }
  }
  return out;
}

export function AppSidebar() {
  const { collapsed, toggle } = useSidebar();
  const { pathname } = useLocation();
  const me = useMe();
  const kind = useAccountKind();
  const logout = useLogout();
  const nav = useMemo(() => (kind ? navFor(kind) : NAV), [kind]);
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>(() => {
    const init: Record<string, boolean> = {};
    for (const entry of nav) {
      if (isGroup(entry)) {
        init[entry.group] = activeChildHref(entry.children, pathname) !== null;
      }
    }
    return init;
  });

  return (
    <aside
      className={cn(
        "sticky top-0 z-30 flex h-screen shrink-0 flex-col border-r border-[var(--sidebar-border)] bg-[var(--sidebar)] text-[var(--sidebar-foreground)] backdrop-blur-xl backdrop-saturate-150 transition-[width] duration-200",
        collapsed ? "w-16" : "w-64",
      )}
    >
      <div
        className={cn(
          "flex h-16 items-center",
          collapsed ? "justify-center px-2" : "justify-between pl-5 pr-3",
        )}
      >
        {!collapsed && (
          <div className="flex min-w-0 items-center gap-2.5">
            <BrandMark />
            <div className="min-w-0 leading-tight">
              <p className="truncate text-[15px] font-semibold tracking-[-0.02em]">CKG Bot</p>
              <p className="truncate text-[11px] text-[var(--muted-foreground)]">
                {kind === "internal" ? "Admin" : kind === "prod" ? "Pemantau" : "Petugas Puskesmas"}
              </p>
            </div>
          </div>
        )}
        <Button
          variant="ghost"
          size="icon"
          onClick={toggle}
          aria-label={collapsed ? "Lebarkan sidebar" : "Ciutkan sidebar"}
          className="h-8 w-8 text-[var(--muted-foreground)]"
        >
          {collapsed ? (
            <ChevronsRight className="h-4 w-4" />
          ) : (
            <ChevronsLeft className="h-4 w-4" />
          )}
        </Button>
      </div>

      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2">
        {nav.map((entry) => {
          if (isGroup(entry)) {
            const Icon = entry.icon;
            const activeHref = activeChildHref(entry.children, pathname);
            const anyChildActive = activeHref !== null;

            if (collapsed) {
              return (
                <Link
                  key={entry.group}
                  to={entry.children[0].href}
                  title={entry.group}
                  className={cn(
                    "flex h-9 items-center justify-center rounded-lg text-sm transition-colors",
                    anyChildActive
                      ? "bg-[var(--sidebar-accent)] text-[var(--sidebar-accent-foreground)] font-medium [&>svg]:text-[var(--primary)]"
                      : "text-[var(--sidebar-foreground)]/85 hover:bg-[var(--sidebar-accent)]/70 [&>svg]:text-[var(--muted-foreground)]",
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                </Link>
              );
            }

            const isOpen = openGroups[entry.group] ?? false;
            return (
              <div key={entry.group}>
                <button
                  onClick={() =>
                    setOpenGroups((o) => ({ ...o, [entry.group]: !o[entry.group] }))
                  }
                  className={cn(
                    "flex h-9 w-full items-center gap-3 rounded-lg px-3 text-[13px] transition-colors",
                    anyChildActive
                      ? "bg-[var(--sidebar-accent)] text-[var(--sidebar-accent-foreground)] font-medium [&>svg]:text-[var(--primary)]"
                      : "text-[var(--sidebar-foreground)]/85 hover:bg-[var(--sidebar-accent)]/70 [&>svg]:text-[var(--muted-foreground)]",
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="flex-1 truncate text-left">{entry.group}</span>
                  <ChevronDown
                    className={cn(
                      "h-3.5 w-3.5 shrink-0 transition-transform duration-150",
                      isOpen && "rotate-180",
                    )}
                  />
                </button>
                {isOpen && (
                  <div className="mt-0.5 space-y-0.5 pl-4">
                    {entry.children.map((child) => {
                      const ChildIcon = child.icon;
                      const active = child.href === activeHref;
                      return (
                        <Link
                          key={child.href}
                          to={child.href}
                          className={cn(
                            "flex h-8 items-center gap-3 rounded-lg px-3 text-[13px] transition-colors",
                            active
                              ? "bg-[var(--sidebar-accent)] text-[var(--sidebar-accent-foreground)] font-medium [&>svg]:text-[var(--primary)]"
                              : "text-[var(--sidebar-foreground)]/85 hover:bg-[var(--sidebar-accent)]/70 [&>svg]:text-[var(--muted-foreground)]",
                          )}
                        >
                          <ChildIcon className="h-3.5 w-3.5 shrink-0" />
                          <span className="truncate">{child.label}</span>
                        </Link>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          }

          const Icon = entry.icon;
          const active =
            pathname === entry.href || pathname.startsWith(`${entry.href}/`);
          return (
            <Link
              key={entry.href}
              to={entry.href}
              className={cn(
                "flex h-9 items-center gap-3 rounded-lg px-3 text-[13px] transition-colors",
                active
                  ? "bg-[var(--sidebar-accent)] text-[var(--sidebar-accent-foreground)] font-medium [&>svg]:text-[var(--primary)]"
                  : "text-[var(--sidebar-foreground)]/85 hover:bg-[var(--sidebar-accent)]/70 [&>svg]:text-[var(--muted-foreground)]",
                collapsed && "justify-center px-0",
              )}
              title={collapsed ? entry.label : undefined}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{entry.label}</span>}
            </Link>
          );
        })}
      </nav>

      <div
        className={cn(
          "border-t border-[var(--sidebar-border)] p-3",
          collapsed && "px-2",
        )}
      >
        {!collapsed ? (
          <div className="flex items-center gap-2.5">
            <span
              aria-hidden
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--secondary)] text-xs font-semibold text-[var(--muted-foreground)]"
            >
              {initials(me.data?.full_name)}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[13px] font-medium">
                {me.data?.full_name ?? "—"}
              </p>
              <p className="truncate text-xs text-[var(--muted-foreground)]">
                {me.data?.email ?? me.data?.username ?? ""}
              </p>
              {me.data?.puskesmas_name && (
                <p className="truncate text-xs text-[var(--muted-foreground)]">
                  {me.data.puskesmas_name}
                </p>
              )}
            </div>
            <Button
              variant="ghost"
              size="icon"
              onClick={logout}
              aria-label="Keluar"
              title="Keluar"
              className="h-8 w-8 text-[var(--muted-foreground)]"
            >
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        ) : (
          <Button
            variant="ghost"
            size="icon"
            onClick={logout}
            aria-label="Keluar"
            className="mx-auto flex h-8 w-8"
          >
            <LogOut className="h-4 w-4" />
          </Button>
        )}
      </div>
    </aside>
  );
}
