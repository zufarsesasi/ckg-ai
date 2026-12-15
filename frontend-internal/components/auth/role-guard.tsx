"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { canOpen } from "@/lib/auth/roles";
import { homeFor, useAuth } from "@/lib/hooks/use-auth";

/** Sends a role away from pages it may not open (see `canOpen`). Mount inside `<RequireAuth>`. */
export function RoleGuard({ children }: { children: React.ReactNode }) {
  const { auth } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const allowed = !auth || canOpen(auth.kind, pathname);

  useEffect(() => {
    if (auth && !allowed) router.replace(homeFor(auth.kind));
  }, [auth, allowed, router]);

  if (!allowed) return null;
  return <>{children}</>;
}
