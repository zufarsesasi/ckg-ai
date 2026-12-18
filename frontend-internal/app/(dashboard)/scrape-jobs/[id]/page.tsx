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
import { ScrapeStatusBadge } from "@/components/scrape/scrape-status-badge";
import { ScrapeLogStream, ScrapeLogHistory } from "@/components/scrape/scrape-log-stream";
import { useCancelScrapeJob, useScrapeJob } from "@/lib/hooks/use-scrape";
import { asApiError } from "@/lib/api/client";

export default function ScrapeJobDetailPage() {
  const { id } = useParams() as { id: string };
  const job = useScrapeJob(id);
  const cancel = useCancelScrapeJob();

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
        <Link to="/scrape-jobs">
          <ArrowLeft className="h-4 w-4" />
          Kembali
        </Link>
      </Button>

      <PageHeader
        title="Detail baca ASIK"
        description={
          job.data
            ? `${job.data.puskesmas_name} • ${job.data.kind.toUpperCase()} • ${job.data.date_filter ?? (job.data.patient_nik ? `NIK ${job.data.patient_nik}` : "—")}`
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

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Status</CardTitle>
          </CardHeader>
          <CardContent>
            {job.data ? <ScrapeStatusBadge status={job.data.status} /> : "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Terbaca</CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data?.scraped_count ?? "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Baru / Diperbarui</CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data
              ? `${job.data.inserted_count ?? 0} / ${job.data.updated_count ?? 0}`
              : "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">Durasi</CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums">
            {job.data?.duration_seconds != null
              ? `${job.data.duration_seconds.toFixed(1)}s`
              : "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">CPU rata-rata / puncak</CardTitle>
          </CardHeader>
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums">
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
          <CardContent className="text-2xl font-semibold tracking-[-0.02em] tabular-nums">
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
        <ScrapeLogStream jobId={id} enabled={live} />
      ) : job.data ? (
        <ScrapeLogHistory jobId={id} />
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
