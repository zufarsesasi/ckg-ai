import { useMemo } from "react";
import { AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { ErrorState } from "@/components/common/error-state";
import { useAsikPreview } from "@/features/patients/use-patients";
import { fmtNum } from "./implausible-notice";
import {
  FormCard,
  StatPill,
  formatValue,
  type FieldRow,
  type FormBlock,
} from "./form-card";

export function EpusToAsikDetail({
  patientId,
  fallbackName,
  fallbackNik,
  filterDate,
  rightSlot,
}: {
  patientId: string;
  fallbackName: string;
  fallbackNik: string;
  // The SIMPUS visit is paired to this row by (NIK, filter_date), so this is
  // the visit's date in SIMPUS.
  filterDate?: string;
  rightSlot?: React.ReactNode;
}) {
  const { data, isLoading, error } = useAsikPreview(patientId, true);

  const blocks = useMemo<FormBlock[]>(() => {
    if (!data) return [];
    const rejected = new Map(
      data.out_of_range.map((o) => [`${o.form}\u0000${o.field}`, o]),
    );
    return Object.entries(data.forms).map(([name, fields]) => {
      const displayName =
        name === "identitas_pasien" ? "Identitas Pasien" : name;
      const rows: FieldRow[] = Object.entries(fields).map(([label, value]) => {
        const bad = rejected.get(`${name}\u0000${label}`);
        return {
          label,
          value: formatValue(value),
          note: bad
            ? `${formatValue(bad.value) ?? "—"}: di luar batas wajar ${fmtNum(bad.lo)}–${fmtNum(bad.hi)}, tidak dikirim`
            : undefined,
        };
      });
      const filled = rows.filter((r) => r.value !== null).length;
      return { name: displayName, filled, total: rows.length, rows };
    });
  }, [data]);

  const totals = useMemo(() => {
    let filled = 0;
    let total = 0;
    let formsWithData = 0;
    for (const b of blocks) {
      filled += b.filled;
      total += b.total;
      if (b.filled > 0) formsWithData += 1;
    }
    return { filled, total, formsWithData };
  }, [blocks]);

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-32 animate-pulse rounded-2xl bg-[var(--muted)]" />
        <div className="h-64 animate-pulse rounded-2xl bg-[var(--muted)]" />
      </div>
    );
  }

  if (error) return <ErrorState error={error} />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="pt-5 sm:pt-6">
          <div className="flex items-start justify-between flex-wrap gap-4">
            <div>
              <div className="flex items-center gap-2 mb-1 flex-wrap">
                <h2 className="text-[22px] font-semibold tracking-[-0.022em] text-[var(--foreground)]">
                  {fallbackName || "(Tanpa Nama)"}
                </h2>
                <Badge variant="warning">
                  Hasil Konversi Otomatis
                </Badge>
              </div>
              {fallbackNik && (
                <div className="mt-1 font-mono text-[13px] tabular-nums text-[var(--muted-foreground)]">
                  NIK: {fallbackNik}
                </div>
              )}
              {filterDate && (
                <div className="mt-1 text-[13px] tabular-nums text-[var(--muted-foreground)]">
                  Tanggal kunjungan SIMPUS: {filterDate}
                </div>
              )}
              <p className="mt-3 max-w-prose text-[13px] leading-relaxed text-[var(--muted-foreground)]">
                Hasil pengisian formulir ASIK secara otomatis dari data
                SIMPUS. Field tanpa sumber di SIMPUS dibiarkan kosong untuk
                diisi manual.
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0 flex-wrap">
              <StatPill
                label="Form"
                value={totals.formsWithData}
                hint={`/ ${blocks.length}`}
                tone="amber"
              />
              <StatPill
                label="Field Terisi"
                value={totals.filled}
                hint={`/ ${totals.total}`}
                tone="green"
              />
              {rightSlot}
            </div>
          </div>
        </CardContent>
      </Card>

      {data.out_of_range.length > 0 && (
        <div className="flex items-start gap-3 rounded-xl bg-[var(--destructive-soft)] px-4 py-3">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--destructive)]" />
          <p className="text-[13px]">
            {data.out_of_range.length} nilai SIMPUS di luar batas wajar dan tidak
            dikirim ke ASIK. Perbaiki datanya di SIMPUS.
          </p>
        </div>
      )}

      {blocks.length === 0 && (
        <Card>
          <CardContent className="py-8 text-center sm:py-8 text-sm text-[var(--muted-foreground)]">
            Tidak ada form yang dapat dikonversi dari data SIMPUS.
          </CardContent>
        </Card>
      )}

      {blocks.map((block) => (
        <FormCard
          key={block.name}
          block={block}
          emptyHint="Form ini tersedia di ASIK untuk pasien tetapi tidak memiliki sumber di SIMPUS. Diisi manual saat input ke ASIK."
        />
      ))}
    </div>
  );
}
