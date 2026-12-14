import { PageHeader } from "@/components/common/page-header";
import { SyncJobList } from "@shared/sync/components/sync-job-list";

export default function SyncProgressPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Progress Sync ASIK"
        description="Riwayat pengisian otomatis form ASIK dari data SIMPUS."
      />
      <SyncJobList />
    </div>
  );
}
