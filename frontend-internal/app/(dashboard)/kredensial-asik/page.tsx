"use client";

import { useState } from "react";
import { AlertTriangle, KeyRound, Trash2 } from "lucide-react";
import { format, parseISO } from "date-fns";
import { id as localeId } from "date-fns/locale/id";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState } from "@/components/common/error-state";
import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { AsikCredentialDialog } from "@/components/asik-credential/asik-credential-dialog";
import {
  useClearMyAsikCredential,
  useMyAsikCredential,
} from "@/lib/hooks/use-asik-credential";
import { asApiError } from "@/lib/api/client";

const NOTES = [
  "Kredensial dipakai CKG Bot untuk login ke ASIK atas nama puskesmas Anda; pastikan akun ASIK puskesmas yang benar.",
  "Password tidak dapat dilihat lagi setelah disimpan — hanya bisa diganti atau dihapus.",
  "Kredensial tidak bisa dicek otomatis (login ASIK memakai captcha); kesalahan baru terlihat saat sinkronisasi gagal.",
  "Login gagal berulang dapat mengunci akun ASIK; CKG Bot menjeda login ASIK setelah 2 kali gagal berturut-turut sampai kredensial diganti.",
  "Menghapus kredensial menghentikan pengisian otomatis ASIK untuk puskesmas Anda.",
] as const;

function formatDateTime(iso: string): string {
  return format(parseISO(iso), "d MMMM yyyy HH:mm", { locale: localeId });
}

export default function KredensialAsikPage() {
  const status = useMyAsikCredential();
  const clear = useClearMyAsikCredential();
  const [editOpen, setEditOpen] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);

  const handleClear = async () => {
    try {
      await clear.mutateAsync();
      toast.success("Kredensial ASIK dihapus");
      setConfirmClear(false);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  const data = status.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Kredensial ASIK"
        description={data?.puskesmas_name ?? "Akun ASIK yang dipakai CKG Bot untuk puskesmas Anda."}
      />

      {status.error && <ErrorState error={status.error} />}

      {data?.paused_at && (
        <div
          role="alert"
          className="flex gap-3 rounded-lg border border-[var(--destructive)] bg-[var(--destructive)]/10 p-4 text-sm"
        >
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[var(--destructive)]" />
          <div className="space-y-1">
            <p className="font-semibold text-[var(--destructive)]">
              Sinkronisasi ke ASIK dijeda
            </p>
            {data.pause_reason && <p>{data.pause_reason}</p>}
            <p>Simpan kredensial yang benar untuk melanjutkan.</p>
          </div>
        </div>
      )}

      {data && !data.paused_at && data.login_failures > 0 && (
        <div
          role="alert"
          className="flex gap-3 rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-800 dark:text-amber-400"
        >
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
          <p>
            Login ASIK terakhir gagal. Periksa kredensial; jika gagal sekali lagi,
            login ASIK akan dijeda.
          </p>
        </div>
      )}

      <Card className="max-w-2xl">
        <CardHeader>
          <div className="flex items-center gap-2">
            <CardTitle className="text-base">Status</CardTitle>
            {data && (
              <span
                className={`rounded-md px-1.5 py-0.5 text-xs font-medium ${
                  data.has_credential
                    ? "bg-green-100 text-green-700"
                    : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                }`}
              >
                {data.has_credential ? "Tersimpan" : "Belum diisi"}
              </span>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {status.isLoading ? (
            <Skeleton className="h-5 w-64" />
          ) : (
            data?.updated_at && (
              <p className="text-sm text-[var(--muted-foreground)]">
                Terakhir diubah {formatDateTime(data.updated_at)}
                {data.updated_by ? ` oleh ${data.updated_by}` : ""}
              </p>
            )
          )}
          <div className="flex gap-2">
            <Button onClick={() => setEditOpen(true)} disabled={!data}>
              <KeyRound className="h-4 w-4" />
              {data?.has_credential ? "Ganti kredensial" : "Isi kredensial"}
            </Button>
            {data?.has_credential && (
              <Button
                variant="destructive"
                onClick={() => setConfirmClear(true)}
                disabled={clear.isPending}
              >
                <Trash2 className="h-4 w-4" />
                Hapus
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle className="text-base">Perlu diperhatikan</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-2 pl-5 text-sm">
            {NOTES.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </CardContent>
      </Card>

      <AsikCredentialDialog
        open={editOpen}
        onOpenChange={setEditOpen}
        replacing={!!data?.has_credential}
      />
      <ConfirmDialog
        open={confirmClear}
        onOpenChange={setConfirmClear}
        title="Hapus kredensial ASIK?"
        description="Pengisian otomatis ASIK untuk puskesmas Anda akan berhenti sampai kredensial diisi lagi."
        confirmLabel="Hapus"
        destructive
        loading={clear.isPending}
        onConfirm={handleClear}
      />
    </div>
  );
}
