import { useMemo, type ReactNode } from "react";
import { format, parseISO } from "date-fns";
import { RefreshCw } from "lucide-react";
import { Link } from "react-router";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Pagination } from "@/components/common/pagination";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { AsyncCombobox } from "@/components/ui/async-combobox";
import { usePuskesmas, usePuskesmasOptions } from "@/lib/hooks/use-puskesmas";
import { useIsAdmin } from "@/lib/hooks/use-is-admin";
import { useAccountKind } from "@/lib/hooks/use-auth";
import { useSyncJobList } from "../use-sync-jobs";
import { useSyncJobsListStore } from "../sync-jobs-list-store";
import { SyncStatus, type SyncJob } from "../types";
import { SYNC_STATUS_LABEL, SyncStatusBadge } from "./sync-status-badge";

const TRIGGER_LABEL: Record<SyncJob["triggered_by_type"], string> = {
  cron: "Otomatis",
  admin: "Admin",
  user: "Petugas",
};

function fmt(iso: string | null): string {
  return iso ? format(parseISO(iso), "yyyy-MM-dd HH:mm") : "—";
}

function fmtDuration(s: number | null): string {
  if (s == null) return "—";
  const m = Math.floor(s / 60);
  const r = Math.round(s % 60);
  return m > 0 ? `${m}m ${r}d` : `${r}d`;
}

/**
 * Sync-job history (ASIK form-fill), newest first. The page passes `rowAction`
 * (a link to the detail page) only for internal admins — the detail endpoint
 * rejects the read-only roles.
 */
export function SyncJobList({
  rowAction,
}: {
  rowAction?: (job: SyncJob) => ReactNode;
}) {
  const isAdmin = useIsAdmin();
  const isStaff = useAccountKind() === "user";
  const page = useSyncJobsListStore((s) => s.page);
  const puskesmasId = useSyncJobsListStore((s) => s.puskesmasId);
  const status = useSyncJobsListStore((s) => s.status);
  const setPage = useSyncJobsListStore((s) => s.setPage);
  const setPuskesmasId = useSyncJobsListStore((s) => s.setPuskesmasId);
  const setStatus = useSyncJobsListStore((s) => s.setStatus);

  const pkDetail = usePuskesmas(puskesmasId || undefined);
  const query = useMemo(
    () => ({
      page,
      size: 20,
      puskesmas_id: puskesmasId || undefined,
      status: status || undefined,
    }),
    [page, puskesmasId, status],
  );
  const jobs = useSyncJobList(query);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        {isAdmin && (
          <div className="w-full space-y-1.5 md:w-72">
            <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Puskesmas</Label>
            <AsyncCombobox
              value={puskesmasId || undefined}
              onChange={(v) => setPuskesmasId(v ?? "")}
              useOptions={usePuskesmasOptions}
              selectedLabel={pkDetail.data?.name}
              placeholder="Pilih puskesmas…"
              allOptionLabel="Semua puskesmas"
            />
          </div>
        )}
        <div className="w-full space-y-1.5 md:w-48">
          <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Status</Label>
          <Select
            value={status || "all"}
            onValueChange={(v) =>
              setStatus(v === "all" ? "" : SyncStatus.parse(v))
            }
          >
            <SelectTrigger className="h-9">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Semua status</SelectItem>
              {SyncStatus.options.map((s) => (
                <SelectItem key={s} value={s}>
                  {SYNC_STATUS_LABEL[s]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {/* User-initiated refresh (no polling, per the app's data rules). */}
        <Button
          variant="outline"
          size="sm"
          className="h-9"
          onClick={() => jobs.refetch()}
          disabled={jobs.isFetching}
        >
          <RefreshCw className={jobs.isFetching ? "animate-spin" : undefined} />
          Muat ulang
        </Button>
      </div>

      {jobs.error && <ErrorState error={jobs.error} />}

      {jobs.data && (
        <>
          <Card className="overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Pasien</TableHead>
                  {isAdmin && <TableHead>Puskesmas</TableHead>}
                  <TableHead>Status</TableHead>
                  <TableHead>Keterangan</TableHead>
                  <TableHead>Form terisi</TableHead>
                  <TableHead>Pemicu</TableHead>
                  <TableHead>Mulai</TableHead>
                  <TableHead>Durasi</TableHead>
                  {rowAction && <TableHead />}
                </TableRow>
              </TableHeader>
              <TableBody>
                {jobs.data.items.map((j) => (
                  <TableRow key={j.id}>
                    <TableCell>
                      <div className="font-medium">{j.patient_name}</div>
                      <div className="font-mono text-[13px] text-[var(--muted-foreground)]">
                        NIK {j.patient_nik}
                      </div>
                    </TableCell>
                    {isAdmin && <TableCell>{j.puskesmas_name}</TableCell>}
                    <TableCell>
                      <SyncStatusBadge status={j.status} />
                    </TableCell>
                    <TableCell className="max-w-xs text-[13px]">
                      <FailureReason reason={j.failure_reason} isStaff={isStaff} />
                    </TableCell>
                    <TableCell className="tabular-nums">
                      {j.forms_succeeded ?? "—"}/{j.forms_total ?? "—"}
                      {!!j.forms_failed && (
                        <span className="ml-2 text-xs text-[var(--destructive)]">
                          {j.forms_failed} gagal
                        </span>
                      )}
                    </TableCell>
                    <TableCell>{TRIGGER_LABEL[j.triggered_by_type]}</TableCell>
                    <TableCell className="whitespace-nowrap text-[13px] tabular-nums text-[var(--muted-foreground)]">
                      {fmt(j.started_at)}
                    </TableCell>
                    <TableCell className="tabular-nums text-[13px] text-[var(--muted-foreground)]">
                      {fmtDuration(j.duration_seconds)}
                    </TableCell>
                    {rowAction && <TableCell>{rowAction(j)}</TableCell>}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {jobs.data.items.length === 0 && (
              <div className="p-6">
                <EmptyState title="Belum ada sync" />
              </div>
            )}
          </Card>
          <Pagination
            page={jobs.data.page}
            pages={jobs.data.pages}
            total={jobs.data.total}
            onPageChange={setPage}
          />
        </>
      )}
    </div>
  );
}

// Staff can act on credential problems themselves, so link them to the page.
function FailureReason({ reason, isStaff }: { reason?: string | null; isStaff: boolean }) {
  if (!reason) return <span className="text-[var(--muted-foreground)]">—</span>;
  return (
    <div className="text-[var(--muted-foreground)]">
      {reason}
      {isStaff && reason.includes("Kredensial ASIK") && (
        <Link to="/kredensial-asik" className="ml-1 font-medium text-[var(--primary)] hover:underline">
          Buka
        </Link>
      )}
    </div>
  );
}
