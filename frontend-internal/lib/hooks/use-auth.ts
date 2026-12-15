"use client";

import { useEffect } from "react";
import { create } from "zustand";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { jwtDecode } from "jwt-decode";
import { getMe, login, logout } from "@/lib/api/auth";
import { SIMPUS_URL } from "@/lib/env";
import {
  clearAuth,
  readAuth,
  writeAuth,
  type AccountKind,
  type StoredAuth,
} from "@/lib/auth/storage";

type AuthState = {
  hydrated: boolean;
  auth: StoredAuth | null;
  setAuth: (a: StoredAuth | null) => void;
  hydrate: () => void;
};

export const useAuthStore = create<AuthState>((set) => ({
  hydrated: false,
  auth: null,
  setAuth: (a) => set({ auth: a }),
  hydrate: () => set({ auth: readAuth(), hydrated: true }),
}));

export function useAuthHydration() {
  const hydrate = useAuthStore((s) => s.hydrate);
  useEffect(() => {
    hydrate();
  }, [hydrate]);
}

export function useAuth() {
  const auth = useAuthStore((s) => s.auth);
  const hydrated = useAuthStore((s) => s.hydrated);
  return { auth, hydrated };
}

export function useLogin() {
  const setAuth = useAuthStore((s) => s.setAuth);
  return useMutation({
    mutationFn: ({
      kind,
      ...input
    }: {
      kind: Exclude<AccountKind, "user">;
      email: string;
      password: string;
    }) =>
      login(kind, input).then((data) => ({ kind, data })),
    onSuccess: ({ kind, data }) => {
      const decoded = jwtDecode<{ exp: number }>(data.access_token);
      const stored: StoredAuth = { token: data.access_token, exp: decoded.exp, kind };
      writeAuth(stored);
      setAuth(stored);
    },
  });
}

export function useLogout() {
  const setAuth = useAuthStore((s) => s.setAuth);
  const qc = useQueryClient();
  return async () => {
    // Revoke server-side BEFORE clearing local state (the axios interceptor
    // needs the token still present to authenticate the logout call). Best-effort:
    // a network/Redis failure must not block the user from logging out locally.
    const kind = useAuthStore.getState().auth?.kind;
    try {
      if (kind) await logout(kind);
    } catch {
      // ignore — proceed with local logout
    }
    clearAuth();
    if (kind === "user") {
      // Puskesmas staff can't use /login (SIMPUS SSO only): go back to SIMPUS.
      // Leave the store/cache alone — clearing them would let RequireAuth (or a
      // refetch's 401) send the page to /login while this full navigation runs.
      window.location.assign(SIMPUS_URL);
      return;
    }
    setAuth(null);
    qc.clear();
  };
}

export const meKeys = {
  me: (kind: AccountKind | null) => ["auth", "me", kind] as const,
};

/** The login pool of the current session, or null when logged out. */
export function useAccountKind(): AccountKind | null {
  return useAuthStore((s) => s.auth?.kind ?? null);
}

/** Where each role lands after login / on `/`. Only internal admins have the dashboard. */
export function homeFor(kind: AccountKind): string {
  return kind === "internal" ? "/dashboard" : "/patients";
}

export function useMe() {
  const kind = useAccountKind();
  return useQuery({
    queryKey: meKeys.me(kind),
    queryFn: () => getMe(kind as AccountKind),
    enabled: kind !== null,
    staleTime: Infinity,
  });
}
