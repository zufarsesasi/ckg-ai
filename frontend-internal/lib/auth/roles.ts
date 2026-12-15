import type { AccountKind } from "@/lib/auth/storage";

// Routes a read-only role (prod admin, puskesmas staff) may open. Everything
// else is internal-admin only. One list drives both the sidebar and the route
// guard, so a page can't be hidden from the menu yet still reachable (or the
// reverse). The backend enforces the same split; this only keeps read-only
// roles from landing on pages that would answer them with 403s.
const READ_ONLY_ROUTES = ["/patients", "/merge-conflicts", "/sync-jobs"] as const;

// Detail pages under an allowed list that are still internal-only
// (`/sync/jobs/{id}` rejects prod tokens server-side).
const INTERNAL_ONLY_SUBROUTES = ["/sync-jobs/"] as const;

export function canOpen(kind: AccountKind, pathname: string): boolean {
  if (kind === "internal") return true;
  if (INTERNAL_ONLY_SUBROUTES.some((p) => pathname.startsWith(p))) return false;
  return READ_ONLY_ROUTES.some((r) => pathname === r || pathname.startsWith(`${r}/`));
}
