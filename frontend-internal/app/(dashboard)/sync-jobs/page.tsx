import { Link } from "react-router";
import { AlertTriangle } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { SyncJobList } from "@/features/sync/components/sync-job-list";
import type { SyncJob } from "@/features/sync/types";
import { useCanManage } from "@/lib/hooks/use-is-admin";
import { useAccountKind } from "@/lib/hooks/use-auth";
import { useMyJadwal } from "@/lib/hooks/use-jadwal";

function OpenJob(job: SyncJob) {
  return (
    <Button variant="ghost" size="sm" asChild>
      <Link to={`/sync-jobs/${job.id}`}>
        Buka
      </Link>
    </Button>
  );
}

// Petugas only (/me is user-token-only): the last scheduled run failed — a
// mapped sentence from the backend, never the raw error.
function LastRunFailed() {
  const jadwal = useMyJadwal();
  const proses = jadwal.data?.proses_terakhir;
  if (proses?.status !== "gagal" || !proses.alasan) return null;
  return (
    <div
      role="alert"
      className="flex gap-3 rounded-xl bg-[var(--destructive-soft)] px-4 py-3 text-sm"
    >
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--destructive)]" />
      <p>
        Proses otomatis terakhir gagal: {proses.alasan}{" "}
        <Link
          to="/jadwal-otomatis"
          className="font-medium text-[var(--primary)] hover:underline"
        >
          Lihat Jadwal Otomatis
        </Link>
      </p>
    </div>
  );
}

export default function SyncJobsPage() {
  // The job detail endpoint is internal-only, so read-only roles get no link.
  const canManage = useCanManage();
  const isPetugas = useAccountKind() === "user";
  return (
    <div className="space-y-6">
      <PageHeader
        title="Progress Sync ASIK"
        description="Riwayat pengisian otomatis form ASIK dari data SIMPUS."
      />
      {isPetugas && <LastRunFailed />}
      <SyncJobList rowAction={canManage ? OpenJob : undefined} />
    </div>
  );
}
