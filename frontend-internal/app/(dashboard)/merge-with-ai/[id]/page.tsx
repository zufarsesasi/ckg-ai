import { Link, useParams } from "react-router";
import { AlertCircle, ArrowLeft, Ban } from "lucide-react";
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
import { MergeStatusBadge } from "@/components/merge/merge-status-badge";
import { MergeLogStream, MergeLogHistory } from "@/components/merge/merge-log-stream";
import { useCancelMergeJob, useMergeJob } from "@/lib/hooks/use-merge";
import { asApiError } from "@/lib/api/client";

export default function MergeJobDetailPage() {
  const { id } = useParams() as { id: string };
  const job = useMergeJob(id);
  const cancel = useCancelMergeJob();

  const handleCancel = async () => {
    try {
      await cancel.mutateAsync(id);
      toast.success("Job dibatalkan");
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
        <Link to="/merge-with-ai">
          <ArrowLeft className="h-4 w-4" />
          Kembali
        </Link>
      </Button>

      <PageHeader
        title="Detail penggabungan"
        description={
          job.data
            ? `${job.data.puskesmas_name} • ${job.data.date_filter ?? (job.data.patient_nik ? `NIK ${job.data.patient_nik}` : "—")}${job.data.force_remerge ? " • force" : ""}`
            : "Memuat…"
        }
        actions={
          cancellable ? (
            <Button
              variant="destructive"
              onClick={handleCancel}
              disabled={cancel.isPending}
            >
              <Ban className="h-4 w-4" />
              Batalkan
            </Button>
          ) : undefined
        }
      />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4 lg:grid-cols-7">
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Status</CardTitle>
          </CardHeader>
          <CardContent>
            {job.data ? <MergeStatusBadge status={job.data.status} /> : "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Kemajuan</CardTitle>
          </CardHeader>
          <CardContent className="text-xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data
              ? `${job.data.processed_count ?? 0} / ${job.data.total_count ?? 0}`
              : "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Berhasil</CardTitle>
          </CardHeader>
          <CardContent className="text-xl font-semibold tracking-[-0.02em] tabular-nums text-[var(--success)]">
            {job.data?.succeeded_count ?? "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Gagal</CardTitle>
          </CardHeader>
          <CardContent className="text-xl font-semibold tracking-[-0.02em] tabular-nums text-[var(--destructive)]">
            {job.data?.failed_count ?? "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Dilewati</CardTitle>
          </CardHeader>
          <CardContent className="text-xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data?.skipped_count ?? "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">CPU rata-rata / puncak</CardTitle>
          </CardHeader>
          <CardContent className="text-xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data?.cpu_avg_pct != null
              ? `${job.data.cpu_avg_pct.toFixed(0)}%`
              : "—"}
            {job.data?.cpu_peak_pct != null && (
              <span className="ml-1 text-xs font-normal text-[var(--muted-foreground)]">
                / {job.data.cpu_peak_pct.toFixed(0)}%
              </span>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">RAM rata-rata / puncak</CardTitle>
          </CardHeader>
          <CardContent className="text-xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data?.mem_avg_mb != null
              ? `${job.data.mem_avg_mb.toFixed(0)}`
              : "—"}
            {job.data?.mem_peak_mb != null && (
              <span className="ml-1 text-xs font-normal text-[var(--muted-foreground)]">
                / {job.data.mem_peak_mb.toFixed(0)} MB
              </span>
            )}
          </CardContent>
        </Card>
      </div>

      {job.data?.error_message && (
        <div className="flex gap-3 rounded-xl bg-[var(--destructive-soft)] px-4 py-3 text-sm">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--destructive)]" />
          <div className="min-w-0 space-y-1">
            <p className="font-medium">Galat</p>
            <p className="font-mono text-xs whitespace-pre-wrap break-words">{job.data.error_message}</p>
          </div>
        </div>
      )}

      {live ? (
        <MergeLogStream jobId={id} enabled={live} />
      ) : job.data ? (
        <MergeLogHistory jobId={id} />
      ) : null}

      {job.data && (
        <Card className="p-5 sm:p-6">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 md:grid-cols-4">
          <Meta label="Mulai" value={fmt(job.data.started_at)} />
          <Meta label="Selesai" value={fmt(job.data.finished_at)} />
          <Meta
            label="Durasi"
            value={
              job.data.duration_seconds != null
                ? `${job.data.duration_seconds.toFixed(1)}s`
                : "—"
            }
          />
          <Meta label="Pemicu" value={job.data.triggered_by_type} />
          <Meta label="Gabung ulang paksa" value={job.data.force_remerge ? "ya" : "tidak"} />
          <Meta label="Celery task" value={job.data.celery_task_id ?? "—"} />
          </dl>
        </Card>
      )}
    </div>
  );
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
