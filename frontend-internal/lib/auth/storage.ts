const KEY = "ckg.auth";
// Kind of a session readAuth() dropped because it expired. The entry itself is
// gone by the time a 401 handler or RequireAuth asks where to send the user, and
// petugas ("user") must go back to SIMPUS, never /login (CLAUDE.md §7.15).
const EXPIRED_KIND_KEY = "ckg.auth.expiredKind";

export type AccountKind = "internal" | "prod" | "user";

const KINDS: readonly AccountKind[] = ["internal", "prod", "user"];

// `kind` is the login pool the token came from — the token itself cannot tell
// an internal admin from a prod admin. A stored session without a valid kind
// (written by an older build) is treated as logged out.
export type StoredAuth = { token: string; exp: number; kind: AccountKind };

export function readAuth(): StoredAuth | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredAuth;
    if (!parsed.token || !parsed.exp || !KINDS.includes(parsed.kind)) {
      window.localStorage.removeItem(KEY);
      return null;
    }
    if (Date.now() >= parsed.exp * 1000) {
      window.localStorage.removeItem(KEY);
      window.localStorage.setItem(EXPIRED_KIND_KEY, parsed.kind);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function writeAuth(auth: StoredAuth) {
  expiredKindMemo = null;
  window.localStorage.removeItem(EXPIRED_KIND_KEY);
  window.localStorage.setItem(KEY, JSON.stringify(auth));
}

export function clearAuth() {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(KEY);
}

// Memo for this page load: StrictMode re-runs effects and several 401s can
// race, and each must get the same answer after the stored key is removed.
let expiredKindMemo: AccountKind | null = null;

/** Kind of the session that just expired. Moves it from storage into memory
 *  for this page load, so a shared browser does not send the next visitor
 *  (after a reload) to SIMPUS too. */
export function takeExpiredKind(): AccountKind | null {
  if (typeof window === "undefined") return null;
  const kind = window.localStorage.getItem(EXPIRED_KIND_KEY) as AccountKind | null;
  if (kind && KINDS.includes(kind)) expiredKindMemo = kind;
  window.localStorage.removeItem(EXPIRED_KIND_KEY);
  return expiredKindMemo;
}
