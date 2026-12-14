"use client";

import Link from "next/link";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { SyncJobList } from "@shared/sync/components/sync-job-list";
import type { SyncJob } from "@shared/sync/types";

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
  return (
    <div className="space-y-6">
      <PageHeader
        title="Sync Jobs"
        description="History of ASIK form-fill sync jobs."
      />
      <SyncJobList rowAction={OpenJob} />
    </div>
  );
}
