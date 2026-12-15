"use client";

import { useAccountKind } from "@/lib/hooks/use-auth";

/**
 * True when the session sees EVERY puskesmas (internal or prod admin) — drives
 * the puskesmas filters. Puskesmas staff are scoped server-side to their own.
 * This is NOT "may change data": use `useCanManage` for that.
 */
export function useIsAdmin(): boolean {
  const kind = useAccountKind();
  return kind === "internal" || kind === "prod";
}

/**
 * True only for internal admins: the one role allowed to start scrapes, merges,
 * syncs, ASIK registrations, or manage puskesmas / users / LLM / cron. Prod
 * admins and puskesmas staff are read-only (the backend enforces it too).
 */
export function useCanManage(): boolean {
  return useAccountKind() === "internal";
}
