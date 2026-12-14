import { Badge } from "@/components/ui/badge";
import type { SyncStatus } from "../types";

const VARIANT: Record<
  SyncStatus,
  "default" | "secondary" | "destructive" | "success" | "warning"
> = {
  pending: "secondary",
  running: "warning",
  success: "success",
  failed: "destructive",
  cancelled: "secondary",
};

export const SYNC_STATUS_LABEL: Record<SyncStatus, string> = {
  pending: "Menunggu",
  running: "Berjalan",
  success: "Berhasil",
  failed: "Gagal",
  cancelled: "Dibatalkan",
};

export function SyncStatusBadge({ status }: { status: SyncStatus }) {
  return <Badge variant={VARIANT[status]}>{SYNC_STATUS_LABEL[status]}</Badge>;
}
