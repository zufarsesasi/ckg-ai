"use client";

import { useEffect } from "react";
import { create } from "zustand";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { jwtDecode } from "jwt-decode";
import { getMe, login, logout, type AccountKind } from "@/lib/api/auth";
import {
  clearAuth,
  readAuth,
  writeAuth,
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

// Which account pool a token belongs to, from its (unverified) `typ` claim —
// only for choosing endpoints/UI; the backend enforces access on every call.
export function accountKindOf(token: string | undefined): AccountKind | null {
  if (!token) return null;
  try {
    const typ = jwtDecode<{ typ?: string }>(token).typ;
    return typ === "admin" || typ === "user" ? typ : null;
  } catch {
    return null;
  }
}

export function useLogin() {
  const setAuth = useAuthStore((s) => s.setAuth);
  return useMutation({
    mutationFn: ({
      kind,
      ...input
    }: {
      kind: AccountKind;
      email: string;
      password: string;
    }) => login(kind, input),
    onSuccess: (data) => {
      const decoded = jwtDecode<{ exp: number }>(data.access_token);
      const stored: StoredAuth = { token: data.access_token, exp: decoded.exp };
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
    const kind = accountKindOf(useAuthStore.getState().auth?.token);
    try {
      if (kind) await logout(kind);
    } catch {
      // ignore — proceed with local logout
    }
    clearAuth();
    setAuth(null);
    qc.clear();
  };
}

export const meKeys = {
  me: (kind: AccountKind | null) => ["me", kind] as const,
};

export function useMe() {
  const token = useAuthStore((s) => s.auth?.token);
  const kind = accountKindOf(token);
  return useQuery({
    queryKey: meKeys.me(kind),
    queryFn: () => getMe(kind!),
    enabled: kind !== null,
    staleTime: Infinity,
  });
}
