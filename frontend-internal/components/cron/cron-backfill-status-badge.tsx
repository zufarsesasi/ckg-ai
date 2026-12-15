import { Badge } from "@/components/ui/badge";
import type { CronBackfillStatus } from "@/lib/api/types";

const VARIANT: Record<
  CronBackfillStatus,
  "default" | "secondary" | "destructive" | "success" | "warning" | "info"
> = {
  pending: "secondary",
  running: "info",
  success: "success",
  failed: "destructive",
  cancelled: "secondary",
};

export function CronBackfillStatusBadge({
  status,
}: {
  status: CronBackfillStatus;
}) {
  return <Badge variant={VARIANT[status]}>{status}</Badge>;
}
