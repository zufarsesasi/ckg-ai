"use client";

import Link from "next/link";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { SyncJobList } from "@/features/sync/components/sync-job-list";
import type { SyncJob } from "@/features/sync/types";
import { useCanManage } from "@/lib/hooks/use-is-admin";

function OpenJob(job: SyncJob) {
  return (
    <Button variant="ghost" size="sm" asChild>
      <Link href={`/sync-jobs/${job.id}`} prefetch={false}>
        Open
      </Link>
    </Button>
  );
}

export default function SyncJobsPage() {
  // The job detail endpoint is internal-only, so read-only roles get no link.
  const canManage = useCanManage();
  return (
    <div className="space-y-6">
      <PageHeader
        title="Progress Sync ASIK"
        description="Riwayat pengisian otomatis form ASIK dari data SIMPUS."
      />
      <SyncJobList rowAction={canManage ? OpenJob : undefined} />
    </div>
  );
}
