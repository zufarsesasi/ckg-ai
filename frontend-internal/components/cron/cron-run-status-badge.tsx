import { Badge } from "@/components/ui/badge";
import { SYNC_STATUS_LABEL } from "@/features/sync/components/sync-status-badge";
import type { CronRunStatus } from "@/lib/api/types";

const VARIANT: Record<
  CronRunStatus,
  "default" | "secondary" | "destructive" | "success" | "warning" | "info"
> = {
  pending: "secondary",
  running: "info",
  success: "success",
  failed: "destructive",
  cancelled: "secondary",
};

export function CronRunStatusBadge({ status }: { status: CronRunStatus }) {
  return <Badge variant={VARIANT[status]}>{SYNC_STATUS_LABEL[status]}</Badge>;
}
