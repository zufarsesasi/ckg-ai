import { Link, useNavigate } from "react-router";
import { useMemo, useState } from "react";
import { format, parseISO } from "date-fns";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Pagination } from "@/components/common/pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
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
import { MergeStatusBadge } from "@/components/merge/merge-status-badge";
import { usePuskesmas, usePuskesmasOptions } from "@/lib/hooks/use-puskesmas";
import {
  useMergeJobList,
  useMergePreview,
  useStartMerge,
} from "@/lib/hooks/use-merge";
import { useMergeJobsListStore } from "@/lib/stores/merge-jobs-list-store";
import { asApiError } from "@/lib/api/client";
import type { MergeJobScope } from "@/lib/api/merge";
import type { MergeStatus } from "@/lib/api/types";

function todayISO(): string {
  return format(new Date(), "yyyy-MM-dd");
}

export default function MergeWithAiPage() {
  const navigate = useNavigate();

  const [startPuskesmasId, setStartPuskesmasId] = useState<string>("");
  const [rangeMode, setRangeMode] = useState<boolean>(false);
  const [startDate, setStartDate] = useState<string>(todayISO());
  const [dateFrom, setDateFrom] = useState<string>(todayISO());
  const [dateTo, setDateTo] = useState<string>(todayISO());
  const [force, setForce] = useState<boolean>(false);

  const startPkDetail = usePuskesmas(startPuskesmasId || undefined);
  // Preview is single-date only — skip in range mode.
  const preview = useMergePreview(
    rangeMode ? undefined : startPuskesmasId || undefined,
    rangeMode ? undefined : startDate || undefined,
  );
  const startMerge = useStartMerge(startPuskesmasId);

  const handleStart = async () => {
    if (!startPuskesmasId) return;
    try {
      if (rangeMode) {
        if (!dateFrom || !dateTo) return;
        const jobs = await startMerge.mutateAsync({
          date_from: dateFrom,
          date_to: dateTo,
          force,
        });
        toast.success(
          `${jobs.length} job merge dimulai (${dateFrom} → ${dateTo})`,
        );
        // Don't navigate — N jobs run sequentially; user watches list.
      } else {
        if (!startDate) return;
        const jobs = await startMerge.mutateAsync({ date: startDate, force });
        toast.success("Job merge dimulai");
        if (jobs[0]) navigate(`/merge-with-ai/${jobs[0].id}`);
      }
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  const matched = preview.data?.matched_count ?? 0;
  const pending = preview.data?.pending_count ?? 0;
  const already = preview.data?.already_merged_count ?? 0;
  const buttonDisabled =
    !startPuskesmasId ||
    startMerge.isPending ||
    (rangeMode
      ? !dateFrom || !dateTo || dateFrom > dateTo
      : !startDate ||
        preview.isLoading ||
        (!force && pending === 0) ||
        (force && matched === 0));

  // List section state
  const page = useMergeJobsListStore((s) => s.page);
  const puskesmasId = useMergeJobsListStore((s) => s.puskesmasId);
  const dateFilter = useMergeJobsListStore((s) => s.dateFilter);
  const status = useMergeJobsListStore((s) => s.status);
  const scope = useMergeJobsListStore((s) => s.scope);
  const setPage = useMergeJobsListStore((s) => s.setPage);
  const setPuskesmasId = useMergeJobsListStore((s) => s.setPuskesmasId);
  const setDateFilter = useMergeJobsListStore((s) => s.setDateFilter);
  const setStatus = useMergeJobsListStore((s) => s.setStatus);
  const setScope = useMergeJobsListStore((s) => s.setScope);

  const filterPkDetail = usePuskesmas(puskesmasId || undefined);
  const query = useMemo(
    () => ({
      page,
      size: 20,
      puskesmas_id: puskesmasId || undefined,
      date_filter: dateFilter || undefined,
      status: (status as MergeStatus) || undefined,
      scope,
    }),
    [page, puskesmasId, dateFilter, status, scope],
  );
  const jobs = useMergeJobList(query);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Penggabungan Data"
        description="Gabungkan data SIMPUS dan ASIK menjadi satu rekaman per pasien yang cocok."
      />

      <Card>
        <CardHeader>
          <CardTitle>Mulai job merge</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-72 max-w-full space-y-1.5">
              <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Puskesmas</Label>
              <AsyncCombobox
                value={startPuskesmasId || undefined}
                onChange={(v) => setStartPuskesmasId(v ?? "")}
                useOptions={usePuskesmasOptions}
                selectedLabel={startPkDetail.data?.name}
                placeholder="Pilih puskesmas…"
              />
            </div>
            {rangeMode ? (
              <>
                <div className="w-44 max-w-full space-y-1.5">
                  <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Tanggal dari</Label>
                  <Input
                    type="date"
                    value={dateFrom}
                    onChange={(e) => setDateFrom(e.target.value)}
                  />
                </div>
                <div className="w-44 max-w-full space-y-1.5">
                  <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Tanggal sampai</Label>
                  <Input
                    type="date"
                    value={dateTo}
                    onChange={(e) => setDateTo(e.target.value)}
                  />
                </div>
              </>
            ) : (
              <div className="w-44 max-w-full space-y-1.5">
                <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Tanggal</Label>
                <Input
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
              </div>
            )}
            <div className="flex h-9 items-center gap-2">
              <Switch
                id="merge-range"
                checked={rangeMode}
                onCheckedChange={setRangeMode}
              />
              <Label htmlFor="merge-range" className="cursor-pointer">
                Rentang tanggal
              </Label>
            </div>
            <div className="flex h-9 items-center gap-2">
              <Switch
                id="merge-force"
                checked={force}
                onCheckedChange={setForce}
              />
              <Label htmlFor="merge-force" className="cursor-pointer">
                Paksa merge ulang
              </Label>
            </div>
            <Button onClick={handleStart} disabled={buttonDisabled}>
              {startMerge.isPending ? "Memulai…" : "Gabungkan"}
            </Button>
          </div>

          <div className="rounded-xl bg-[var(--muted)]/60 px-4 py-3 text-[13px] text-[var(--muted-foreground)]">
            {rangeMode ? (
              !startPuskesmasId || !dateFrom || !dateTo ? (
                "Pilih puskesmas dan rentang tanggal. Satu job merge akan dibuat per hari dan dijalankan berurutan."
              ) : dateFrom > dateTo ? (
                <span className="text-[var(--destructive)]">
                  Tanggal dari harus sama dengan atau sebelum Tanggal sampai.
                </span>
              ) : (
                <>
                  Akan membuat{" "}
                  <span className="font-medium text-[var(--foreground)] tabular-nums">
                    {Math.round(
                      (Date.parse(dateTo) - Date.parse(dateFrom)) /
                        86_400_000,
                    ) + 1}
                  </span>{" "}
                  job merge, satu per hari dari {dateFrom} sampai {dateTo},
                  dijalankan berurutan. Hari tanpa pasien yang cocok selesai
                  seketika.
                </>
              )
            ) : !startPuskesmasId || !startDate ? (
              "Pilih puskesmas dan tanggal untuk melihat berapa banyak pasien yang cocok dan memenuhi syarat."
            ) : preview.isLoading ? (
              "Memeriksa pasien yang cocok…"
            ) : preview.error ? (
              <span className="text-[var(--destructive)]">
                {asApiError(preview.error).message}
              </span>
            ) : matched === 0 ? (
              "Tidak ada pasien yang cocok pada tanggal ini — pilih tanggal lain atau jalankan Baca ASIK terlebih dahulu."
            ) : force ? (
              <>
                <span className="font-medium text-[var(--foreground)] tabular-nums">{matched}</span> pasien yang
                cocok akan di-merge ulang ({already} sudah memiliki data
                gabungan, {pending} belum di-merge).
              </>
            ) : pending === 0 ? (
              <>
                Semua {matched} pasien yang cocok pada tanggal ini sudah
                memiliki data gabungan. Aktifkan{" "}
                <span className="font-medium text-[var(--foreground)] tabular-nums">Paksa merge ulang</span> untuk
                menjalankan lagi.
              </>
            ) : (
              <>
                <span className="font-medium text-[var(--foreground)] tabular-nums">{pending}</span> pasien yang
                cocok menunggu merge ({already} sudah di-merge dari {matched}).
              </>
            )}
          </div>

          {startMerge.error && <ErrorState error={startMerge.error} />}
        </CardContent>
      </Card>

      <div className="space-y-4">
        <h2 className="text-[17px] font-semibold tracking-[-0.022em]">Job penggabungan terbaru</h2>
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-64 max-w-full space-y-1.5">
            <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Puskesmas</Label>
            <AsyncCombobox
              value={puskesmasId || undefined}
              onChange={(v) => setPuskesmasId(v ?? "")}
              useOptions={usePuskesmasOptions}
              selectedLabel={filterPkDetail.data?.name}
              placeholder="Pilih puskesmas…"
              allOptionLabel="Semua puskesmas"
            />
          </div>
          <div className="w-44 max-w-full space-y-1.5">
            <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Tanggal</Label>
            <div className="flex gap-1">
              <Input
                type="date"
                value={dateFilter}
                onChange={(e) => setDateFilter(e.target.value)}
                className="flex-1"
              />
              {dateFilter && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-9 px-2 text-[var(--muted-foreground)]"
                  onClick={() => setDateFilter("")}
                  title="Hapus filter tanggal"
                  aria-label="Hapus filter tanggal"
                >
                  ×
                </Button>
              )}
            </div>
          </div>
          <div className="w-44 max-w-full space-y-1.5">
            <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Status</Label>
            <Select
              value={status || "all"}
              onValueChange={(v) =>
                setStatus(v === "all" ? "" : (v as MergeStatus))
              }
            >
              <SelectTrigger className="h-9">
                <SelectValue placeholder="Semua status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Semua status</SelectItem>
                <SelectItem value="pending">Menunggu</SelectItem>
                <SelectItem value="running">Berjalan</SelectItem>
                <SelectItem value="success">Berhasil</SelectItem>
                <SelectItem value="failed">Gagal</SelectItem>
                <SelectItem value="cancelled">Dibatalkan</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="w-44 max-w-full space-y-1.5">
            <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Cakupan</Label>
            <Select
              value={scope}
              onValueChange={(v) => setScope(v as MergeJobScope)}
            >
              <SelectTrigger className="h-9">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Semua</SelectItem>
                <SelectItem value="puskesmas">Satu puskesmas</SelectItem>
                <SelectItem value="patient">Per NIK</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        {jobs.error && <ErrorState error={jobs.error} />}

        {jobs.data && (
          <>
            <Card className="overflow-hidden">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Puskesmas</TableHead>
                    <TableHead>NIK</TableHead>
                    <TableHead>Tanggal</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Kemajuan</TableHead>
                    <TableHead>Paksa ulang</TableHead>
                    <TableHead>Mulai</TableHead>
                    <TableHead>Durasi</TableHead>
                    <TableHead></TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {jobs.data.items.map((j) => (
                    <TableRow key={j.id}>
                      <TableCell className="font-medium">
                        {j.puskesmas_name}
                      </TableCell>
                      <TableCell className="font-mono text-[13px]">
                        {j.patient_nik ?? "—"}
                      </TableCell>
                      <TableCell>{j.date_filter ?? "—"}</TableCell>
                      <TableCell>
                        <MergeStatusBadge status={j.status} />
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-[13px] tabular-nums text-[var(--muted-foreground)]">
                        {j.total_count != null
                          ? `${j.processed_count ?? 0}/${j.total_count} • ✓${j.succeeded_count ?? 0} ✗${j.failed_count ?? 0} ⤳${j.skipped_count ?? 0}`
                          : "—"}
                      </TableCell>
                      <TableCell className="text-[13px]">
                        {j.force_remerge ? "ya" : "tidak"}
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-[13px] tabular-nums text-[var(--muted-foreground)]">
                        {j.started_at
                          ? format(parseISO(j.started_at), "yyyy-MM-dd HH:mm")
                          : "—"}
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-[13px] tabular-nums text-[var(--muted-foreground)]">
                        {j.duration_seconds != null
                          ? `${j.duration_seconds.toFixed(1)}s`
                          : "—"}
                      </TableCell>
                      <TableCell>
                        <Button variant="ghost" size="sm" asChild>
                          <Link
                            to={`/merge-with-ai/${j.id}`}
                          >
                            Buka
                          </Link>
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {jobs.data.items.length === 0 && (
                <div className="p-6">
                  <EmptyState title="Belum ada job penggabungan" />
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
    </div>
  );
}
