import { useEffect } from "react";
import { useNavigate } from "react-router";
import { useAuth } from "@/lib/hooks/use-auth";
import { takeExpiredKind } from "@/lib/auth/storage";
import { SIMPUS_URL } from "@/lib/env";

/** Where a signed-out visitor goes: petugas whose session expired back to
 *  SIMPUS (they cannot use /login, CLAUDE.md §7.15), everyone else to `to`. */
export function redirectSignedOut(navigate: (to: string, o: { replace: boolean }) => void, to: string) {
  if (takeExpiredKind() === "user") window.location.assign(SIMPUS_URL);
  else navigate(to, { replace: true });
}

export function RequireAuth({
  children,
  redirectTo = "/login",
}: {
  children: React.ReactNode;
  redirectTo?: string;
}) {
  const { auth, hydrated } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (hydrated && !auth) {
      redirectSignedOut(navigate, redirectTo);
    }
  }, [hydrated, auth, navigate, redirectTo]);

  if (!hydrated) {
    return (
      <div className="flex h-screen items-center justify-center text-sm text-[var(--muted-foreground)]">
        Loading…
      </div>
    );
  }
  if (!auth) return null;
  return <>{children}</>;
}
