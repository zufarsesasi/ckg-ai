import { Badge } from "@/components/ui/badge";
import { SYNC_STATUS_LABEL } from "@/features/sync/components/sync-status-badge";
import type { ScrapeStatus } from "@/lib/api/types";

const VARIANT: Record<
  ScrapeStatus,
  "default" | "secondary" | "destructive" | "success" | "warning" | "info"
> = {
  pending: "secondary",
  running: "info",
  success: "success",
  failed: "destructive",
  cancelled: "secondary",
};

export function ScrapeStatusBadge({ status }: { status: ScrapeStatus }) {
  return <Badge variant={VARIANT[status]}>{SYNC_STATUS_LABEL[status]}</Badge>;
}
