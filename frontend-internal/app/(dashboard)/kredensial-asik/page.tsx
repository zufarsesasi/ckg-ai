import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  Loader2,
  ShieldCheck,
  Trash2,
  XCircle,
} from "lucide-react";
import { format, parseISO } from "date-fns";
import { id as localeId } from "date-fns/locale/id";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState } from "@/components/common/error-state";
import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { AsikCredentialDialog } from "@/components/asik-credential/asik-credential-dialog";
import {
  useAsikCredentialCheckStream,
  useClearMyAsikCredential,
  useMyAsikCredential,
  useStartMyAsikCredentialCheck,
} from "@/lib/hooks/use-asik-credential";
import { asApiError } from "@/lib/api/client";
import type { AsikCredCheck } from "@/lib/api/types";

const NOTES = [
  "Kredensial dipakai CKG Bot untuk login ke ASIK atas nama puskesmas Anda; pastikan akun ASIK puskesmas yang benar.",
  "Password tidak dapat dilihat lagi setelah disimpan — hanya bisa diganti atau dihapus.",
  "ASIK hanya mengizinkan satu sesi per akun. Saat CKG Bot berjalan, petugas yang membuka ASIK dengan akun yang sama akan keluar (logout), dan sebaliknya. Pilih jam Jadwal Otomatis di luar jam pelayanan.",
  "Tombol “Cek kredensial” mencoba login ke ASIK sekali dengan kredensial tersimpan (paling sering 5 menit sekali). Menyimpan kredensial tidak otomatis mengeceknya.",
  "Login gagal berulang dapat mengunci akun ASIK; CKG Bot menjeda login ASIK setelah 2 kali gagal berturut-turut sampai kredensial diganti.",
  "Menghapus kredensial menghentikan pengisian otomatis ASIK untuk puskesmas Anda.",
] as const;

function formatDateTime(iso: string): string {
  return format(parseISO(iso), "d MMMM yyyy HH:mm", { locale: localeId });
}

const CHECK_STYLE = {
  ok: { box: "bg-[var(--success-soft)]", icon: "text-[var(--success)]", Icon: CheckCircle2 },
  wrong_credentials: {
    box: "bg-[var(--destructive-soft)]",
    icon: "text-[var(--destructive)]",
    Icon: XCircle,
  },
  failed: { box: "bg-[var(--warning-soft)]", icon: "text-[var(--warning)]", Icon: AlertTriangle },
} as const;

function CheckResult({ check }: { check: AsikCredCheck }) {
  if (check.status === "running") return null;
  const { box, icon, Icon } = CHECK_STYLE[check.status];
  return (
    <div role="status" className={`flex gap-3 rounded-xl px-4 py-3 text-sm text-[var(--foreground)] ${box}`}>
      <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${icon}`} />
      <div className="space-y-1">
        <p className="font-semibold">{check.message}</p>
        {check.checked_at && (
          <p className="text-[13px] text-[var(--muted-foreground)]">
            Terakhir dicek {formatDateTime(check.checked_at)}
            {check.checked_by ? ` oleh ${check.checked_by}` : ""}
          </p>
        )}
      </div>
    </div>
  );
}

export default function KredensialAsikPage() {
  const status = useMyAsikCredential();
  const clear = useClearMyAsikCredential();
  const startCheck = useStartMyAsikCredentialCheck();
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
  const lastCheck = data?.last_check ?? null;
  const checking = lastCheck?.status === "running";
  useAsikCredentialCheckStream(checking);

  const handleCheck = async () => {
    try {
      await startCheck.mutateAsync();
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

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
          className="flex max-w-2xl gap-3 rounded-xl bg-[var(--destructive-soft)] px-4 py-3 text-sm text-[var(--foreground)]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--destructive)]" />
          <div className="space-y-1">
            <p className="font-semibold">Login ASIK dijeda</p>
            {data.pause_reason && <p>{data.pause_reason}</p>}
            <p>Simpan kredensial yang benar untuk melanjutkan.</p>
          </div>
        </div>
      )}

      {data && !data.paused_at && data.login_failures > 0 && (
        <div
          role="alert"
          className="flex max-w-2xl gap-3 rounded-xl bg-[var(--warning-soft)] px-4 py-3 text-sm text-[var(--foreground)]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--warning)]" />
          <p>
            Login ASIK terakhir gagal. Periksa kredensial; jika gagal sekali lagi,
            login ASIK akan dijeda.
          </p>
        </div>
      )}

      <Card className="max-w-2xl">
        <CardHeader>
          <div className="flex items-center gap-2">
            <CardTitle>Status</CardTitle>
            {data && (
              <Badge variant={data.has_credential ? "success" : "secondary"}>
                {data.has_credential ? "Tersimpan" : "Belum diisi"}
              </Badge>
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
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setEditOpen(true)} disabled={!data}>
              <KeyRound className="h-4 w-4" />
              {data?.has_credential ? "Ganti kredensial" : "Isi kredensial"}
            </Button>
            {data?.has_credential && !data.paused_at && (
              <Button
                variant="secondary"
                onClick={handleCheck}
                disabled={checking || startCheck.isPending}
              >
                {checking || startCheck.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <ShieldCheck className="h-4 w-4" />
                )}
                {checking || startCheck.isPending ? "Mengecek login ASIK…" : "Cek kredensial"}
              </Button>
            )}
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
          {data?.has_credential && lastCheck && <CheckResult check={lastCheck} />}
        </CardContent>
      </Card>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>Perlu diperhatikan</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-2.5 pl-5 text-sm leading-relaxed marker:text-[var(--muted-foreground)]">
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
