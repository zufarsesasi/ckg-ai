import { Link, useParams } from "react-router";
import { AlertCircle, ArrowLeft, Ban, User } from "lucide-react";
import { format, parseISO } from "date-fns";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ErrorState } from "@/components/common/error-state";
import { SyncStatusBadge } from "@/features/sync/components/sync-status-badge";
import { SyncLogStream, SyncLogHistory } from "@/components/sync/sync-log-stream";
import { useCancelSyncJob, useSyncJob } from "@/lib/hooks/use-sync";
import type { SyncJobDetail } from "@/features/sync/types";
import { asApiError } from "@/lib/api/client";

export default function SyncJobDetailPage() {
  const { id } = useParams() as { id: string };
  const job = useSyncJob(id);
  const cancel = useCancelSyncJob();

  const handleCancel = async () => {
    try {
      await cancel.mutateAsync(id);
      toast.success("Sync dibatalkan");
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  if (job.error) return <ErrorState error={job.error} />;

  const live =
    job.data?.status === "pending" || job.data?.status === "running";
  const cancellable = live;

  return (
    <div className="space-y-6">
      <Button variant="ghost" size="sm" asChild className="h-8 -ml-2 px-2">
        <Link to="/sync-jobs">
          <ArrowLeft className="h-4 w-4" />
          Kembali
        </Link>
      </Button>

      <PageHeader
        title="Sync ASIK"
        description={
          job.data
            ? `${job.data.patient_name} • NIK ${job.data.patient_nik} • ${job.data.puskesmas_name}`
            : "Memuat…"
        }
        actions={
          job.data ? (
            <>
              <Button variant="outline" asChild>
                <Link to={`/patients/${job.data.patient_id}`}>
                  <User className="h-4 w-4" />
                  Lihat pasien
                </Link>
              </Button>
              {cancellable && (
                <Button
                  variant="destructive"
                  onClick={handleCancel}
                  disabled={cancel.isPending}
                >
                  <Ban className="h-4 w-4" />
                  Batalkan
                </Button>
              )}
            </>
          ) : undefined
        }
      />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
              Status
            </CardTitle>
          </CardHeader>
          <CardContent>
            {job.data ? <SyncStatusBadge status={job.data.status} /> : "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
              Total form
            </CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data?.forms_total ?? "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
              Terkirim
            </CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums text-[var(--success)]">
            {job.data?.forms_succeeded ?? "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
              Gagal
            </CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums text-[var(--destructive)]">
            {job.data?.forms_failed ?? "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
              Dilewati
            </CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data?.forms_skipped ?? "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
              Durasi
            </CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data?.duration_seconds != null
              ? `${job.data.duration_seconds.toFixed(1)}s`
              : "—"}
          </CardContent>
        </Card>
      </div>

      {job.data?.error_message && (
        <div className="flex gap-3 rounded-xl bg-[var(--destructive-soft)] px-4 py-3 text-sm">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--destructive)]" />
          <div className="min-w-0 space-y-1">
            <p className="font-medium">Galat</p>
            <p className="font-mono text-xs whitespace-pre-wrap break-words">
              {job.data.error_message}
            </p>
          </div>
        </div>
      )}

      {job.data?.notes && (
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
              Hasil per form
            </CardTitle>
          </CardHeader>
          <CardContent>
            <pre className="rounded-xl bg-[var(--muted)] p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap">
              {job.data.notes}
            </pre>
          </CardContent>
        </Card>
      )}

      {job.data && !live && job.data.status === "success" && (
        <DefaultFillsCard job={job.data} />
      )}

      {live ? (
        <SyncLogStream jobId={id} enabled={live} />
      ) : job.data ? (
        <SyncLogHistory jobId={id} />
      ) : null}

      {job.data && (
        <Card className="p-5 sm:p-6">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 md:grid-cols-4">
          <Meta label="Mulai" value={fmt(job.data.started_at)} />
          <Meta label="Selesai" value={fmt(job.data.finished_at)} />
          <Meta label="Pemicu" value={job.data.triggered_by_type} />
          <Meta label="Celery task" value={job.data.celery_task_id ?? "—"} />
          </dl>
        </Card>
      )}
    </div>
  );
}

// Required ASIK questions CKG Bot answered with a safe default because SIMPUS
// had no value (patients.asik_default_fills). Only the patient's latest sync
// keeps this list.
function DefaultFillsCard({ job }: { job: SyncJobDetail }) {
  const fills = job.asik_default_fills ?? [];
  return (
    <Card className="overflow-hidden">
      <CardHeader className="pb-1">
        <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
          Nilai default yang diisi CKG Bot
        </CardTitle>
      </CardHeader>
      <CardContent>
        {!job.asik_default_fills_is_latest ? (
          <p className="text-[13px] text-[var(--muted-foreground)]">
            Daftar nilai default hanya tersimpan untuk sync terakhir pasien ini.
          </p>
        ) : fills.length === 0 ? (
          <p className="text-[13px] text-[var(--muted-foreground)]">
            Tidak ada pertanyaan wajib yang diisi dengan nilai default.
          </p>
        ) : (
          <div className="divide-y divide-[var(--hairline)] rounded-xl bg-[var(--muted)]/60">
            {fills.map((f, i) => (
              <div
                key={`${f.layanan}-${f.question}-${i}`}
                className="grid gap-3 px-4 py-2.5 text-[13px]"
                style={{ gridTemplateColumns: "1fr 2fr 1fr" }}
              >
                <span className="text-[var(--muted-foreground)]">{f.layanan ?? "—"}</span>
                <span>{f.question ?? "—"}</span>
                <span className="font-medium">{fmtFill(f.value)}</span>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function fmtFill(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "string" || typeof v === "number") return String(v);
  if (typeof v === "boolean") return v ? "Ya" : "Tidak";
  return JSON.stringify(v);
}

function fmt(iso: string | null) {
  return iso ? format(parseISO(iso), "yyyy-MM-dd HH:mm:ss") : "—";
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-[13px] text-[var(--muted-foreground)]">{label}</dt>
      <dd className="mt-0.5 truncate font-mono text-[13px]">{value}</dd>
    </div>
  );
}
