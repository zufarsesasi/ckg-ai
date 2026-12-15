import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { jwtDecode } from "jwt-decode";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { BrandMark } from "@/components/common/brand-mark";
import { simpusSso } from "@/lib/api/auth";
import { asApiError } from "@/lib/api/client";
import { writeAuth, type StoredAuth } from "@/lib/auth/storage";
import { SIMPUS_URL } from "@/lib/env";
import { useAuthStore } from "@/lib/hooks/use-auth";

// SIMPUS → CKG Bot single sign-on. SIMPUS's "CKG Bot" menu sends puskesmas
// staff here with a 60-second launch token in the URL hash (#token=…; a hash
// never reaches a server log or Referer). We drop it from the address bar
// before anything else, exchange it once for a "user" session, then land on
// /patients.
export default function SsoPage() {
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);
  const [error, setError] = useState<string | null>(null);
  // StrictMode runs effects twice in dev; the launch token is single-use
  // (the backend rejects a replayed jti), so post it exactly once.
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const token = new URLSearchParams(window.location.hash.slice(1)).get("token");
    window.history.replaceState(null, "", window.location.pathname + window.location.search);

    (async () => {
      if (!token) {
        setError("Token masuk tidak ditemukan. Buka CKG Bot lagi dari menu SIMPUS.");
        return;
      }
      try {
        const data = await simpusSso(token);
        const { exp } = jwtDecode<{ exp: number }>(data.access_token);
        const stored: StoredAuth = { token: data.access_token, exp, kind: "user" };
        writeAuth(stored);
        setAuth(stored);
        navigate("/patients", { replace: true });
      } catch (err) {
        setError(asApiError(err).message);
      }
    })();
  }, [navigate, setAuth]);

  if (!error) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 text-[15px] text-[var(--muted-foreground)]">
        <BrandMark size="lg" className="animate-pulse" />
        Masuk dari SIMPUS…
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-6 px-4">
      <BrandMark size="lg" />
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>Gagal masuk dari SIMPUS</CardTitle>
          <CardDescription className="whitespace-pre-line">{error}</CardDescription>
        </CardHeader>
        <CardContent>
          {/* Plain <a>: SIMPUS is outside this app (and its basePath). */}
          <Button asChild size="lg" className="w-full">
            <a href={SIMPUS_URL}>Kembali ke SIMPUS</a>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
