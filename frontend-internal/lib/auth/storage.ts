"use client";

const KEY = "ckg.auth";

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
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function writeAuth(auth: StoredAuth) {
  window.localStorage.setItem(KEY, JSON.stringify(auth));
}

export function clearAuth() {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(KEY);
}
