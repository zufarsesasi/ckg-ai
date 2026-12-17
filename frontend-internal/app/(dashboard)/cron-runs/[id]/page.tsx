import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RefreshCcw, RotateCw, XCircle } from "lucide-react";
import { format, parseISO } from "date-fns";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ErrorState } from "@/components/common/error-state";
import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { CronRunStatusBadge } from "@/components/cron/cron-run-status-badge";
import { ScrapeStatusBadge } from "@/components/scrape/scrape-status-badge";
import { MergeStatusBadge } from "@/components/merge/merge-status-badge";
import {
  cronRunKeys,
  useCancelCronRun,
  useCronRun,
  useCronRunSyncSummary,
  useRetryCronRun,
} from "@/lib/hooks/use-cron-runs";
import { mergeKeys, useMergeJob } from "@/lib/hooks/use-merge";
import { scrapeKeys, useScrapeJob } from "@/lib/hooks/use-scrape";
import { asApiError } from "@/lib/api/client";
import type { CronRun, CronStep } from "@/lib/api/types";

const STEP_LABEL: Record<CronStep, string> = {
  simpus: "Tarik SIMPUS",
  asik: "Baca ASIK",
  epus: "ePuskesmas",
  merge: "Penggabungan",
  sync: "Isi ASIK",
  create: "Daftarkan ke ASIK",
};

export default function CronRunDetailPage() {
  const { id } = useParams() as { id: string };
  const navigate = useNavigate();
  const qc = useQueryClient();
  const run = useCronRun(id);
  const cancel = useCancelCronRun();
  const retry = useRetryCronRun();
  const [cancelOpen, setCancelOpen] = useState(false);

  const onRefresh = async () => {
    const r = run.data;
    const tasks = [
      qc.invalidateQueries({ queryKey: cronRunKeys.detail(id) }),
      // The sync step has no child job id to key off, so Refresh must ask for
      // its aggregate explicitly or the row would stay stale.
      qc.invalidateQueries({ queryKey: cronRunKeys.syncSummary(id) }),
    ];
    if (r?.asik_scrape_job_id) {
      tasks.push(
        qc.invalidateQueries({
          queryKey: scrapeKeys.detail(r.asik_scrape_job_id),
        }),
      );
    }
    if (r?.merge_job_id) {
      tasks.push(
        qc.invalidateQueries({ queryKey: mergeKeys.detail(r.merge_job_id) }),
      );
    }
    await Promise.all(tasks);
  };

  if (run.error) return <ErrorState error={run.error} />;
  if (!run.data) {
    return (
      <div className="space-y-6">
        <PageHeader title="Jadwal harian" description="Memuat…" />
      </div>
    );
  }

  const r = run.data;
  const canCancel = r.status === "pending" || r.status === "running";
  const canRetry = r.status === "failed" || r.status === "cancelled";

  const onCancel = async () => {
    try {
      await cancel.mutateAsync(r.id);
      toast.success("Jadwal harian dibatalkan");
      setCancelOpen(false);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  const onRetry = async () => {
    try {
      const newRun = await retry.mutateAsync(r.id);
      toast.success("Dijalankan ulang");
      navigate(`/cron-runs/${newRun.id}`);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  return (
    <div className="space-y-6">
      <Button variant="ghost" size="sm" asChild className="h-8 -ml-2 px-2">
        <Link to="/cron-runs">
          <ArrowLeft className="h-4 w-4" />
          Kembali
        </Link>
      </Button>

      <PageHeader
        title={`Jadwal harian · ${r.puskesmas_name}`}
        description={`Target ${r.target_date}`}
        actions={
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={onRefresh}
              disabled={run.isFetching}
            >
              <RotateCw
                className={`h-4 w-4 ${run.isFetching ? "animate-spin" : ""}`}
              />
              Muat ulang
            </Button>
            {canCancel && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setCancelOpen(true)}
                disabled={cancel.isPending}
              >
                <XCircle className="h-4 w-4" />
                Batalkan
              </Button>
            )}
            {canRetry && (
              <Button size="sm" onClick={onRetry} disabled={retry.isPending}>
                <RefreshCcw className="h-4 w-4" />
                Jalankan ulang
              </Button>
            )}
          </div>
        }
      />

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between gap-3">
            <CardTitle>Ringkasan</CardTitle>
            <CronRunStatusBadge status={r.status} />
          </div>
          <CardDescription>
            {r.failed_step
              ? `Gagal di langkah ${STEP_LABEL[r.failed_step]}`
              : r.current_step
                ? `Langkah ${STEP_LABEL[r.current_step]} · percobaan ${r.current_step_attempt}`
                : ""}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-x-6 gap-y-2 text-[13px] tabular-nums text-[var(--muted-foreground)]">
          <div>
            <span className="font-medium text-[var(--foreground)]">Mulai: </span>
            {r.started_at
              ? format(parseISO(r.started_at), "yyyy-MM-dd HH:mm")
              : "—"}
          </div>
          <div>
            <span className="font-medium text-[var(--foreground)]">Selesai: </span>
            {r.finished_at
              ? format(parseISO(r.finished_at), "yyyy-MM-dd HH:mm")
              : "—"}
          </div>
          {r.error_message && (
            <div className="col-span-2 mt-2">
              <span className="font-medium text-[var(--foreground)]">Galat: </span>
              <pre className="mt-2 whitespace-pre-wrap break-words rounded-xl bg-[var(--muted)] p-4 font-mono text-xs leading-relaxed text-[var(--foreground)]">
                {r.error_message}
              </pre>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="space-y-3">
        <h2 className="text-[17px] font-semibold tracking-[-0.022em]">Langkah</h2>
        <Card className="divide-y divide-[var(--hairline)] overflow-hidden">
          <SimpusStepRow run={r} />
          <ChildScrapeJobRow label="Baca ASIK" jobId={r.asik_scrape_job_id} />
          <ChildMergeJobRow label="Penggabungan" jobId={r.merge_job_id} />
          <SyncStepRow runId={r.id} />
        </Card>
      </div>

      <ConfirmDialog
        open={cancelOpen}
        onOpenChange={setCancelOpen}
        title="Batalkan jadwal harian ini?"
        description="Langkah yang sedang berjalan dibatalkan, dan langkah sesudahnya tidak dijalankan."
        confirmLabel="Batalkan"
        destructive
        loading={cancel.isPending}
        onConfirm={onCancel}
      />
    </div>
  );
}

/** The SIMPUS pull has no job row (the task raises on failure, CronStep docs),
 * so its state is read off the run: failed here, running now, or finished
 * because a later step has started. */
function SimpusStepRow({ run }: { run: CronRun }) {
  const later =
    run.asik_scrape_job_id !== null ||
    run.merge_job_id !== null ||
    (run.failed_step !== null && run.failed_step !== "simpus") ||
    (run.current_step !== null && run.current_step !== "simpus") ||
    run.status === "success";
  const state =
    run.failed_step === "simpus"
      ? "Gagal"
      : run.current_step === "simpus" && run.status === "running"
        ? "Berjalan"
        : later
          ? "Selesai"
          : "Belum mulai";
  return (
    <div className="flex items-center justify-between gap-3 px-5 py-4">
      <div className="min-w-0">
        <p className="text-sm font-medium">Tarik SIMPUS</p>
        <p className="mt-0.5 text-[13px] text-[var(--muted-foreground)]">
          Kunjungan CKG tanggal {run.target_date}
        </p>
      </div>
      <span className="text-[13px] text-[var(--muted-foreground)]">{state}</span>
    </div>
  );
}

/** The SYNC step has no single child job — it fans out to one SyncJob per
 * patient — so it shows aggregate progress instead of a job link. Before the
 * step starts `total` is null and the row reads "Belum mulai", matching how the
 * scrape/merge rows render a null job id. */
function SyncStepRow({ runId }: { runId: string }) {
  const summary = useCronRunSyncSummary(runId);
  const s = summary.data;
  const done = s ? s.success + s.failed + s.cancelled : 0;
  return (
    <div className="flex items-center justify-between gap-3 px-5 py-4">
      <div className="min-w-0">
        <p className="text-sm font-medium">Isi dan daftarkan ke ASIK</p>
        <p className="mt-0.5 truncate text-[13px] tabular-nums text-[var(--muted-foreground)]">
          {s && s.total !== null
            ? `${done}/${s.total} pasien${s.failed ? ` · ${s.failed} gagal` : ""}${
                s.running ? ` · ${s.running} berjalan` : ""
              }`
            : "Belum mulai"}
        </p>
      </div>
      {/* No "Open" link: the sync-jobs list has no cron_run_id filter, so it
          would land on an unfiltered list rather than this run's jobs. */}
      <span className="text-[13px] text-[var(--muted-foreground)]">
        {s && s.total !== null && done >= s.total ? "Selesai" : "—"}
      </span>
    </div>
  );
}

function ChildScrapeJobRow({
  label,
  jobId,
}: {
  label: string;
  jobId: string | null;
}) {
  const job = useScrapeJob(jobId ?? undefined);
  return (
    <div className="flex items-center justify-between gap-3 px-5 py-4">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <p className="text-sm font-medium">{label}</p>
          {job.data ? <ScrapeStatusBadge status={job.data.status} /> : null}
        </div>
        <p className="mt-0.5 truncate font-mono text-xs text-[var(--muted-foreground)]">
          {jobId ?? "Belum mulai"}
        </p>
      </div>
      {jobId ? (
        <Button variant="ghost" size="sm" asChild>
          <Link to={`/scrape-jobs/${jobId}`}>
            Buka
          </Link>
        </Button>
      ) : (
        <span className="text-[13px] text-[var(--muted-foreground)]">—</span>
      )}
    </div>
  );
}

function ChildMergeJobRow({
  label,
  jobId,
}: {
  label: string;
  jobId: string | null;
}) {
  const job = useMergeJob(jobId ?? undefined);
  return (
    <div className="flex items-center justify-between gap-3 px-5 py-4">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <p className="text-sm font-medium">{label}</p>
          {job.data ? <MergeStatusBadge status={job.data.status} /> : null}
        </div>
        <p className="mt-0.5 truncate font-mono text-xs text-[var(--muted-foreground)]">
          {jobId ?? "Belum mulai"}
        </p>
      </div>
      {jobId ? (
        <Button variant="ghost" size="sm" asChild>
          <Link to={`/merge-with-ai/${jobId}`}>
            Buka
          </Link>
        </Button>
      ) : (
        <span className="text-[13px] text-[var(--muted-foreground)]">—</span>
      )}
    </div>
  );
}
