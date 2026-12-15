import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { AlertTriangle } from "lucide-react";
import { zodResolver } from "@hookform/resolvers/zod";
import { toast } from "sonner";
import { AsikCredIn, type AsikCredInput } from "@/lib/api/types";
import { useSetMyAsikCredential } from "@/lib/hooks/use-asik-credential";
import { applyApiErrorToForm } from "@/lib/api/form-errors";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const KNOWN_FIELDS = ["email", "password"] as const;
const EMPTY: AsikCredInput = { email: "", password: "" };

/** Staff set/replace their puskesmas' ASIK credential. Never prefilled (write-only). */
export function AsikCredentialDialog({
  open,
  onOpenChange,
  replacing,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  replacing: boolean;
}) {
  const set = useSetMyAsikCredential();
  const form = useForm<AsikCredInput>({
    resolver: zodResolver(AsikCredIn),
    defaultValues: EMPTY,
  });

  useEffect(() => {
    if (open) form.reset(EMPTY);
  }, [open, form]);

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await set.mutateAsync(values);
      toast.success("Kredensial ASIK disimpan");
      onOpenChange(false);
    } catch (err) {
      applyApiErrorToForm(err, form.setError, KNOWN_FIELDS);
    }
  });

  const { errors } = form.formState;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{replacing ? "Ganti kredensial ASIK" : "Isi kredensial ASIK"}</DialogTitle>
          <DialogDescription>
            Masukkan akun ASIK milik puskesmas Anda.
          </DialogDescription>
        </DialogHeader>
        <div className="flex gap-3 rounded-xl bg-[var(--warning-soft)] px-4 py-3 text-[13px] leading-relaxed text-[var(--foreground)]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--warning)]" />
          <p>
            Pastikan username dan password benar. Kredensial tidak bisa dicek
            sekarang; login gagal berulang dapat mengunci akun ASIK, dan CKG Bot
            menjeda login setelah 2 kali gagal.
          </p>
        </div>
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="asik-email">Username / email ASIK</Label>
            <Input id="asik-email" autoComplete="off" {...form.register("email")} />
            {errors.email && (
              <p className="text-xs text-[var(--destructive)]">{errors.email.message}</p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="asik-password">Password ASIK</Label>
            <Input
              id="asik-password"
              type="password"
              autoComplete="new-password"
              {...form.register("password")}
            />
            {errors.password && (
              <p className="text-xs text-[var(--destructive)]">{errors.password.message}</p>
            )}
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={set.isPending}
            >
              Batal
            </Button>
            <Button type="submit" disabled={set.isPending}>
              {set.isPending ? "Menyimpan…" : "Simpan"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
