import { Fragment, useMemo, useState } from "react";
import { format, parseISO } from "date-fns";
import { ChevronDown, ChevronRight, Loader2, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Label } from "@/components/ui/label";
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
import { AsyncCombobox } from "@/components/ui/async-combobox";
import { usePuskesmas, usePuskesmasOptions } from "@/lib/hooks/use-puskesmas";
import {
  useClearMergeConflictCache,
  useMergeConflictSummary,
} from "@/lib/hooks/use-merge-conflicts";
import { Button } from "@/components/ui/button";
import { useCanManage, useIsAdmin } from "@/lib/hooks/use-is-admin";

const TOP_OPTIONS = [10, 20, 50] as const;

export default function MergeConflictsPage() {
  const [puskesmasId, setPuskesmasId] = useState<string | undefined>(undefined);
  const [top, setTop] = useState<number>(50);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const isAdmin = useIsAdmin();
  const canManage = useCanManage();
  const pkDetail = usePuskesmas(puskesmasId);

  const query = useMemo(
    () => ({ puskesmas_id: puskesmasId, top }),
    [puskesmasId, top],
  );
  const summary = useMergeConflictSummary(query);
  const data = summary.data;
  const clearCache = useClearMergeConflictCache();
  // computing = backend is recomputing in the background (cold cache / refresh);
  // treat it as loading so we never render the empty placeholder payload.
  const computing = !!data?.computing;
  const summaryLoading =
    summary.isLoading ||
    computing ||
    (summary.isFetching && !summary.isPlaceholderData);
  const summaryRefreshing =
    !summaryLoading && (summary.isFetching || clearCache.isPending);

  const toggle = (id: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analisis Konflik"
        description="Pertanyaan yang jawabannya berbeda antara SIMPUS dan ASIK setelah digabungkan."
      />

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {/* Puskesmas staff are scoped to their own puskesmas server-side. */}
        {isAdmin && (
          <div className="space-y-1.5">
            <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Puskesmas</Label>
            <AsyncCombobox
              value={puskesmasId}
              onChange={(v) => setPuskesmasId(v)}
              useOptions={usePuskesmasOptions}
              selectedLabel={pkDetail.data?.name}
              placeholder="Pilih puskesmas…"
              allOptionLabel="Semua puskesmas"
            />
          </div>
        )}
        <div className="space-y-1.5">
          <Label className="text-[13px] font-normal text-[var(--muted-foreground)]">Tampilkan</Label>
          <Select
            value={String(top)}
            onValueChange={(v) => setTop(Number(v))}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {TOP_OPTIONS.map((n) => (
                <SelectItem key={n} value={String(n)}>
                  {n} teratas
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {data && !computing && data.computed_at && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-[var(--muted-foreground)]">
          <span>
            <span className="font-medium tabular-nums text-[var(--foreground)]">
              {data.total_patients.toLocaleString()}
            </span>{" "}
            pasien cocok (12 bulan terakhir)
          </span>
          <span className="inline-flex items-center gap-2">
            <span>
              Dihitung{" "}
              {format(parseISO(data.computed_at!), "yyyy-MM-dd HH:mm")}
              {data.cache_hit ? " · dari cache" : " · baru"}
              {summaryRefreshing && (
                <span className="ml-2 inline-flex items-center gap-1">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  memperbarui…
                </span>
              )}
            </span>
            {canManage && data.cache_hit && (
              <Button
                size="sm"
                variant="outline"
                className="h-7 gap-1 px-2.5 text-xs"
                onClick={() => clearCache.mutate(puskesmasId)}
                disabled={clearCache.isPending}
              >
                <RefreshCw
                  className={`h-3 w-3 ${clearCache.isPending ? "animate-spin" : ""}`}
                />
                Hitung ulang
              </Button>
            )}
          </span>
        </div>
      )}

      {summary.error && <ErrorState error={summary.error} />}

      {summaryLoading && (
        <Card className="flex flex-col items-center justify-center gap-3 px-6 py-16 text-sm text-[var(--muted-foreground)]">
          <Loader2 className="h-6 w-6 animate-spin text-[var(--muted-foreground)]" />
          <div className="text-center">
            <div className="font-medium text-[var(--foreground)]">
              Memuat analisis konflik…
            </div>
            <div className="mt-1 max-w-md text-[13px]">
              Perhitungan pertama memeriksa data gabungan setiap pasien cocok
              pada cakupan ini. Hasilnya disimpan selama 24 jam.
            </div>
          </div>
        </Card>
      )}

      {!summaryLoading && data && (
        <Card className="overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-8"></TableHead>
                <TableHead>Bagian</TableHead>
                <TableHead>Pertanyaan</TableHead>
                <TableHead className="text-right">Pasien terdampak</TableHead>
                <TableHead className="text-right">%</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.conflicts.map((c) => {
                const id = `${c.section}::${c.merged_key}`;
                const isOpen = expanded.has(id);
                return (
                  <Fragment key={id}>
                    <TableRow
                      className="cursor-pointer"
                      onClick={() => toggle(id)}
                    >
                      <TableCell className="w-8 align-top">
                        {isOpen ? (
                          <ChevronDown className="h-4 w-4 text-[var(--muted-foreground)]" />
                        ) : (
                          <ChevronRight className="h-4 w-4 text-[var(--muted-foreground)]" />
                        )}
                      </TableCell>
                      <TableCell className="align-top font-medium">
                        {c.section_label}
                      </TableCell>
                      <TableCell className="align-top text-[var(--muted-foreground)]">{c.merged_key}</TableCell>
                      <TableCell className="text-right align-top tabular-nums">
                        {c.conflict_count.toLocaleString()}
                      </TableCell>
                      <TableCell className="text-right align-top tabular-nums">
                        {c.conflict_pct.toFixed(2)}%
                      </TableCell>
                    </TableRow>
                    {isOpen && (
                      <TableRow className="hover:bg-transparent">
                        <TableCell></TableCell>
                        <TableCell colSpan={4} className="py-3">
                          <div className="overflow-hidden rounded-xl bg-[var(--muted)]/60 text-sm">
                            <div className="grid grid-cols-2 divide-x divide-[var(--hairline)]">
                              <div className="p-3">
                                <div className="mb-1 text-xs font-semibold text-[var(--info)]">
                                  ASIK
                                </div>
                                <div className="break-words text-[13px] leading-snug text-[var(--foreground)]">
                                  {c.asik_question ?? "—"}
                                </div>
                              </div>
                              <div className="p-3">
                                <div className="mb-1 text-xs font-semibold text-[var(--success)]">
                                  SIMPUS
                                </div>
                                <div className="break-words text-[13px] leading-snug text-[var(--foreground)]">
                                  {c.epus_question ?? "—"}
                                </div>
                              </div>
                            </div>
                          </div>
                        </TableCell>
                      </TableRow>
                    )}
                  </Fragment>
                );
              })}
            </TableBody>
          </Table>
          {data.conflicts.length === 0 && (
            <div className="p-6">
              <EmptyState
                title="Tidak ada konflik"
                description={
                  data.total_patients === 0
                    ? "Belum ada pasien cocok dengan data gabungan pada cakupan ini."
                    : "Semua pasien cocok memiliki jawaban yang sama di SIMPUS dan ASIK."
                }
              />
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
