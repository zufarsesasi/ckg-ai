import { Link } from "react-router";
import { useMemo } from "react";
import { format, parseISO } from "date-fns";
import { PageHeader } from "@/components/common/page-header";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Pagination } from "@/components/common/pagination";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { AsyncCombobox } from "@/components/ui/async-combobox";
import { CronRunStatusBadge } from "@/components/cron/cron-run-status-badge";
import { CronBackfillListSection } from "@/components/cron/cron-backfill-list-section";
import { useCronRunsListStore } from "@/lib/stores/cron-runs-list-store";
import { usePuskesmas, usePuskesmasOptions } from "@/lib/hooks/use-puskesmas";
import { useCronRunList } from "@/lib/hooks/use-cron-runs";
import type { CronRunStatus } from "@/lib/api/types";

const STATUSES: CronRunStatus[] = [
  "pending",
  "running",
  "success",
  "failed",
  "cancelled",
];

export default function CronRunsPage() {
  const puskesmasId = useCronRunsListStore((s) => s.puskesmasId);
  const status = useCronRunsListStore((s) => s.status);
  const page = useCronRunsListStore((s) => s.page);
  const setPuskesmasId = useCronRunsListStore((s) => s.setPuskesmasId);
  const setStatus = useCronRunsListStore((s) => s.setStatus);
  const setPage = useCronRunsListStore((s) => s.setPage);

  const pkDetail = usePuskesmas(puskesmasId || undefined);
  const query = useMemo(
    () => ({
      page,
      size: 20,
      puskesmas_id: puskesmasId || undefined,
      status: (status || undefined) as CronRunStatus | undefined,
    }),
    [page, puskesmasId, status],
  );
  const runs = useCronRunList(query);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Jadwal Harian"
        description="Riwayat proses harian terjadwal dan yang dijalankan manual."
      />

      <CronBackfillListSection />

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="space-y-1.5">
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
        <div className="space-y-1.5">
          <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Status</Label>
          <Select
            value={status || "all"}
            onValueChange={(v) =>
              setStatus(v === "all" ? "" : (v as CronRunStatus))
            }
          >
            <SelectTrigger className="h-9">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Semua status</SelectItem>
              {STATUSES.map((s) => (
                <SelectItem key={s} value={s}>
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {runs.error && <ErrorState error={runs.error} />}

      {runs.data && (
        <>
          <Card className="overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Puskesmas</TableHead>
                  <TableHead>Tanggal data</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Langkah</TableHead>
                  <TableHead>Mulai</TableHead>
                  <TableHead></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {runs.data.items.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="font-medium">
                      {r.puskesmas_name}
                    </TableCell>
                    <TableCell>{r.target_date}</TableCell>
                    <TableCell>
                      <CronRunStatusBadge status={r.status} />
                    </TableCell>
                    <TableCell className="text-[13px] text-[var(--muted-foreground)] uppercase">
                      {r.status === "failed" && r.failed_step
                        ? `${r.failed_step} (gagal)`
                        : r.current_step
                          ? `${r.current_step} (percobaan ${r.current_step_attempt})`
                          : "—"}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-[13px] tabular-nums text-[var(--muted-foreground)]">
                      {r.started_at
                        ? format(parseISO(r.started_at), "yyyy-MM-dd HH:mm")
                        : "—"}
                    </TableCell>
                    <TableCell>
                      <Button variant="ghost" size="sm" asChild>
                        <Link to={`/cron-runs/${r.id}`}>
                          Buka
                        </Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {runs.data.items.length === 0 && (
              <div className="p-6">
                <EmptyState title="Belum ada proses harian" />
              </div>
            )}
          </Card>
          <Pagination
            page={runs.data.page}
            pages={runs.data.pages}
            total={runs.data.total}
            onPageChange={setPage}
          />
        </>
      )}
    </div>
  );
}
