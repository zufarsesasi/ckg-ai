import { Badge } from "@/components/ui/badge";
import type { MergeStatus } from "@/lib/api/types";

const VARIANT: Record<
  MergeStatus,
  "default" | "secondary" | "destructive" | "success" | "warning" | "info"
> = {
  pending: "secondary",
  running: "info",
  success: "success",
  failed: "destructive",
  cancelled: "secondary",
};

export function MergeStatusBadge({ status }: { status: MergeStatus }) {
  return <Badge variant={VARIANT[status]}>{status}</Badge>;
}
