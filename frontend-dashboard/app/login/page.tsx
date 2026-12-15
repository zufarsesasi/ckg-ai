"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth, useLogin } from "@/lib/hooks/use-auth";
import { applyApiErrorToForm } from "@/lib/api/form-errors";
import type { AccountKind } from "@/lib/api/auth";

const KINDS: { kind: AccountKind; label: string }[] = [
  { kind: "user", label: "Petugas Puskesmas" },
  { kind: "admin", label: "Admin" },
];

const LoginSchema = z.object({
  email: z.string().email(),
  password: z.string().min(1),
});
type LoginValues = z.infer<typeof LoginSchema>;

export default function LoginPage() {
  const router = useRouter();
  const { auth, hydrated } = useAuth();
  const login = useLogin();
  const [kind, setKind] = useState<AccountKind>("user");

  useEffect(() => {
    if (hydrated && auth) router.replace("/patients");
  }, [hydrated, auth, router]);

  const form = useForm<LoginValues>({
    resolver: zodResolver(LoginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await login.mutateAsync({ ...values, kind });
      router.replace("/patients");
    } catch (err) {
      applyApiErrorToForm(err, form.setError, ["email", "password"] as const);
    }
  });

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>CKG</CardTitle>
          <CardDescription>Sign in to continue.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="space-y-4">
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
                      ? "rounded-md bg-[var(--card)] px-3 py-1.5 text-xs font-semibold shadow-sm"
                      : "rounded-md px-3 py-1.5 text-xs font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  }
                >
                  {k.label}
                </button>
              ))}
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
        </CardContent>
      </Card>
    </div>
  );
}
