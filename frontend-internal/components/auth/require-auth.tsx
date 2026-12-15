import { useEffect } from "react";
import { useNavigate } from "react-router";
import { useAuth } from "@/lib/hooks/use-auth";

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
      navigate(redirectTo, { replace: true });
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
