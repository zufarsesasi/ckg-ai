"use client";

import { accountKindOf, useAuth } from "@/lib/hooks/use-auth";

export function useIsAdmin(): boolean {
  const { auth } = useAuth();
  return accountKindOf(auth?.token) === "admin";
}
