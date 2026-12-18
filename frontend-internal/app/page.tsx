import { useEffect } from "react";
import { useNavigate } from "react-router";
import { homeFor, useAuth } from "@/lib/hooks/use-auth";
import { redirectSignedOut } from "@/components/auth/require-auth";

export default function RootPage() {
  const { auth, hydrated } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (!hydrated) return;
    if (auth) navigate(homeFor(auth.kind), { replace: true });
    else redirectSignedOut(navigate, "/login");
  }, [hydrated, auth, navigate]);

  return (
    <div className="flex h-screen items-center justify-center text-sm text-[var(--muted-foreground)]">
      Loading…
    </div>
  );
}
