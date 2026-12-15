import { useEffect } from "react";
import { useNavigate } from "react-router";
import { homeFor, useAuth } from "@/lib/hooks/use-auth";

export default function RootPage() {
  const { auth, hydrated } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (!hydrated) return;
    navigate(auth ? homeFor(auth.kind) : "/login", { replace: true });
  }, [hydrated, auth, navigate]);

  return (
    <div className="flex h-screen items-center justify-center text-sm text-[var(--muted-foreground)]">
      Loading…
    </div>
  );
}
