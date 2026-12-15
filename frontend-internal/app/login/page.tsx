import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { BrandMark } from "@/components/common/brand-mark";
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
    <div className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div className="mb-8 flex flex-col items-center text-center">
        <BrandMark size="lg" />
        <h1 className="mt-5 text-[32px] font-semibold leading-tight tracking-[-0.03em]">CKG Bot</h1>
        <p className="mt-1 text-[15px] text-[var(--muted-foreground)]">
          Masuk untuk memantau pengisian CKG ke ASIK.
        </p>
      </div>
      <Card className="w-full max-w-sm">
        <CardContent className="pt-6 sm:pt-7">
          <form onSubmit={onSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <div
                role="radiogroup"
                aria-label="Jenis akun"
                className="grid h-9 grid-cols-2 rounded-[10px] bg-[var(--secondary)]/70 p-0.5"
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
                        ? "rounded-[8px] bg-[var(--card)] px-2 text-[13px] font-medium shadow-[0_1px_3px_rgb(0_0_0/0.1),0_0_0_0.5px_rgb(0_0_0/0.04)]"
                        : "rounded-[8px] px-2 text-[13px] font-medium text-[var(--muted-foreground)] transition-colors hover:text-[var(--foreground)]"
                    }
                  >
                    {k.label}
                  </button>
                ))}
              </div>
              <p className="pt-1 text-xs text-[var(--muted-foreground)]">{selected?.helper}</p>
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
              <Label htmlFor="password">Kata sandi</Label>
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
            <Button type="submit" size="lg" className="w-full" disabled={login.isPending}>
              {login.isPending ? "Memproses…" : "Masuk"}
            </Button>
          </form>
        </CardContent>
      </Card>
      <p className="mt-6 max-w-sm text-center text-[13px] text-[var(--muted-foreground)]">
        Petugas puskesmas masuk dari SIMPUS lewat menu CKG Bot.
      </p>
    </div>
  );
}
