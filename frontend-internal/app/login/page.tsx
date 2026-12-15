import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { homeFor, useAuth, useLogin } from "@/lib/hooks/use-auth";
import { applyApiErrorToForm } from "@/lib/api/form-errors";
import type { AccountKind } from "@/lib/auth/storage";

// Puskesmas staff ("user") sign in only from SIMPUS (menu CKG Bot → /sso).
type LoginKind = Exclude<AccountKind, "user">;

const KINDS: { kind: LoginKind; label: string; helper: string }[] = [
  { kind: "prod", label: "Pemantau", helper: "Melihat data semua puskesmas (hanya baca)." },
  { kind: "internal", label: "Admin", helper: "Mengelola platform." },
];

const LoginSchema = z.object({
  email: z.string().email(),
  password: z.string().min(1),
});
type LoginValues = z.infer<typeof LoginSchema>;

export default function LoginPage() {
  const navigate = useNavigate();
  const { auth, hydrated } = useAuth();
  const login = useLogin();
  const [kind, setKind] = useState<LoginKind>("internal");

  useEffect(() => {
    if (hydrated && auth) navigate(homeFor(auth.kind), { replace: true });
  }, [hydrated, auth, navigate]);

  const form = useForm<LoginValues>({
    resolver: zodResolver(LoginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await login.mutateAsync({ ...values, kind });
      navigate(homeFor(kind), { replace: true });
    } catch (err) {
      applyApiErrorToForm(err, form.setError, ["email", "password"] as const);
    }
  });

  const selected = KINDS.find((k) => k.kind === kind);

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>CKG</CardTitle>
          <CardDescription>Masuk untuk melanjutkan.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <div
                role="radiogroup"
                aria-label="Jenis akun"
                className="grid grid-cols-2 rounded-lg border border-[var(--border)] bg-[var(--muted)]/40 p-0.5"
              >
                {KINDS.map((k) => (
                  <button
                    key={k.kind}
                    type="button"
                    role="radio"
                    aria-checked={kind === k.kind}
                    onClick={() => setKind(k.kind)}
                    className={
                      kind === k.kind
                        ? "rounded-md bg-[var(--card)] px-2 py-1.5 text-xs font-semibold shadow-sm"
                        : "rounded-md px-2 py-1.5 text-xs font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                    }
                  >
                    {k.label}
                  </button>
                ))}
              </div>
              <p className="text-xs text-[var(--muted-foreground)]">{selected?.helper}</p>
            </div>
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                {...form.register("email")}
              />
              {form.formState.errors.email && (
                <p className="text-xs text-[var(--destructive)]">
                  {form.formState.errors.email.message}
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                {...form.register("password")}
              />
              {form.formState.errors.password && (
                <p className="text-xs text-[var(--destructive)]">
                  {form.formState.errors.password.message}
                </p>
              )}
            </div>
            <Button type="submit" className="w-full" disabled={login.isPending}>
              {login.isPending ? "Signing in..." : "Sign in"}
            </Button>
          </form>
          <p className="mt-4 text-xs text-[var(--muted-foreground)]">
            Petugas puskesmas masuk dari SIMPUS lewat menu CKG Bot.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
