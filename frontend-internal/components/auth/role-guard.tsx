import { useEffect } from "react";
import { useNavigate, useLocation } from "react-router";
import { canOpen } from "@/lib/auth/roles";
import { homeFor, useAuth } from "@/lib/hooks/use-auth";

/** Sends a role away from pages it may not open (see `canOpen`). Mount inside `<RequireAuth>`. */
export function RoleGuard({ children }: { children: React.ReactNode }) {
  const { auth } = useAuth();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const allowed = !auth || canOpen(auth.kind, pathname);

  useEffect(() => {
    if (auth && !allowed) navigate(homeFor(auth.kind), { replace: true });
  }, [auth, allowed, navigate]);

  if (!allowed) return null;
  return <>{children}</>;
}
