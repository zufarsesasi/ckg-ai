import { AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { formatValue, type FieldRow } from "./form-card";

// Tatalaksana (follow-up treatment) lives inside the ASIK source blob as
// `scraped_asik_data.tatalaksana` (see scrapers/asik/CLAUDE.md). It is ASIK-only
// data — the merge does not consume it — so it renders in the ASIK source tab.
// This is a pure presentational component: it reads the already-decrypted blob
// and never fetches.

type JsonRecord = Record<string, unknown>;

const isRecord = (v: unknown): v is JsonRecord =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const asRecord = (v: unknown): JsonRecord => (isRecord(v) ? v : {});
const asArray = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const asStr = (v: unknown): string | null =>
  typeof v === "string" && v.trim() ? v.trim() : null;

function titleCase(s: string): string {
  return s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

// Flatten a row's `form_data` ({question: answer}, incl. indexed repeats like
// "Pilih obat (2)") into label/value rows in their original (form) order.
function formDataRows(formData: unknown): FieldRow[] {
  return Object.entries(asRecord(formData))
    .filter(([k]) => !k.startsWith("_"))
    .map(([label, value]) => ({ label, value: formatValue(value) }));
}

type TataRow = {
  kelompok: string | null;
  name: string | null;
  hasil: string | null;
  statusText: string;
  isDone: boolean;
  formError: string | null;
  fields: FieldRow[];
};

function parseRow(raw: unknown): TataRow {
  const r = asRecord(raw);
  const status = (asStr(r.status) ?? "").toLowerCase();
  const statusLabel = asStr(r.status_label);
  const isDone = status !== "belum_dilakukan" && status !== "";
  return {
    kelompok: asStr(r.kelompok_skrinning),
    name: asStr(r.tatalaksana_name),
    hasil: asStr(r.hasil_pemeriksaan),
    // Backend only prettifies "belum_dilakukan" → "Belum tatalaksana"; for other
    // statuses status_label echoes the raw enum, so title-case it for display.
    statusText:
      statusLabel && statusLabel.toLowerCase() !== status
        ? statusLabel
        : titleCase(asStr(r.status) ?? "—"),
    isDone,
    formError: asStr(r.form_read_error),
    fields: formDataRows(r.form_data),
  };
}

export function TatalaksanaCard({ data }: { data: unknown }) {
  const t = asRecord(data);
  const error = asStr(t.error);
  const rows = asArray(t.rows).map(parseRow);

  if (rows.length === 0 && !error) return null;

  const klaster = asStr(t.klaster);
  const screeningDate = asStr(t.screening_date);
  const doneCount = rows.filter((r) => r.isDone).length;

  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b border-[var(--hairline)] px-5 py-4 sm:px-6">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="text-[15px] font-semibold text-[var(--foreground)]">
              Tatalaksana
            </h3>
            {klaster && (
              <span className="text-[13px] text-[var(--muted-foreground)]">
                {klaster}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {screeningDate && (
              <span className="text-[13px] tabular-nums text-[var(--muted-foreground)]">
                {screeningDate}
              </span>
            )}
            {rows.length > 0 && (
              <Badge variant="info" className="tabular-nums">
                {doneCount} / {rows.length} tertatalaksana
              </Badge>
            )}
          </div>
        </div>
      </CardHeader>

      <CardContent className="divide-y divide-[var(--hairline)] p-0 sm:p-0">
        {error && (
          <div className="px-5 py-3 sm:px-6">
            <div className="flex items-start gap-2 rounded-xl bg-[var(--destructive-soft)] px-4 py-3 text-sm text-[var(--foreground)]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--destructive)]" />
              <span>Gagal memuat tatalaksana: {error}</span>
            </div>
          </div>
        )}

        {rows.map((row, idx) => (
          <div key={`${row.name ?? "row"}-${idx}`} className="space-y-3 px-5 py-4 sm:px-6">
            <div className="flex items-start justify-between gap-3 flex-wrap">
              <div>
                {row.kelompok && (
                  <div className="text-xs text-[var(--muted-foreground)]">
                    {row.kelompok}
                  </div>
                )}
                <div className="text-sm font-semibold text-[var(--foreground)]">
                  {row.name ?? "—"}
                </div>
                {row.hasil && (
                  <div className="text-[13px] text-[var(--muted-foreground)]">
                    {row.hasil}
                  </div>
                )}
              </div>
              <Badge
                variant={row.isDone ? "success" : "destructive"}
                className="shrink-0"
              >
                {row.statusText}
              </Badge>
            </div>

            {row.formError && (
              <div className="flex items-start gap-2 rounded-xl bg-[var(--warning-soft)] px-4 py-3 text-sm text-[var(--foreground)]">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--warning)]" />
                <span>Form gagal dibaca: {row.formError}</span>
              </div>
            )}

            {row.fields.length > 0 ? (
              <div className="divide-y divide-[var(--hairline)] rounded-xl bg-[var(--muted)]/60">
                {row.fields.map((f, i) => (
                  <div
                    key={`${f.label}-${i}`}
                    className="grid grid-cols-[2fr_1fr] items-start gap-4 px-4 py-2.5"
                  >
                    <span className="text-[13px] text-[var(--muted-foreground)]">
                      {f.label}
                    </span>
                    <span
                      className={cn(
                        "text-sm",
                        f.value === null
                          ? "text-[var(--muted-foreground)]"
                          : "font-medium text-[var(--foreground)]",
                      )}
                    >
                      {f.value ?? "—"}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              !row.formError && (
                <div className="text-[13px] text-[var(--muted-foreground)]">
                  {row.isDone
                    ? "Tidak ada detail form."
                    : "Belum tatalaksana — belum ada tindak lanjut yang dicatat."}
                </div>
              )
            )}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
