import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export type FieldRow = {
  label: string;
  value: string | null;
  /** Shown instead of the value, in the destructive tone (e.g. a SIMPUS value
   *  outside its numeric bounds that is not sent to ASIK). */
  note?: string;
};

export type FormBlock = {
  name: string;
  filled: number;
  total: number;
  rows: FieldRow[];
};

export function formatValue(v: unknown): string | null {
  if (v === null || v === undefined || v === "") return null;
  if (typeof v === "boolean") return v ? "Ya" : "Tidak";
  if (typeof v === "number") return String(v);
  if (typeof v === "string") return v.trim() || null;
  return JSON.stringify(v);
}

export function FormCard({
  block,
  emptyHint,
}: {
  block: FormBlock;
  emptyHint?: string;
}) {
  const empty = block.rows.length === 0;
  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b border-[var(--hairline)] px-5 py-4 sm:px-6">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <h3 className="text-[15px] font-semibold text-[var(--foreground)]">
            {block.name}
          </h3>
          <Badge
            variant={
              block.filled === 0
                ? "secondary"
                : block.filled === block.total
                  ? "success"
                  : "warning"
            }
            className="tabular-nums"
          >
            {empty ? "Tidak ada field" : `${block.filled} / ${block.total} terisi`}
          </Badge>
        </div>
      </CardHeader>
      {empty ? (
        <CardContent className="py-4 text-[13px] text-[var(--muted-foreground)] sm:py-4">
          {emptyHint ?? "Tidak ada data."}
        </CardContent>
      ) : (
        <div className="divide-y divide-[var(--hairline)]">
          {block.rows.map((row, idx) => (
            <div
              key={`${row.label}-${idx}`}
              className="grid items-start gap-4 px-5 py-2.5 sm:px-6"
              // 2fr/1fr set inline (not the grid-cols-[2fr_1fr] arbitrary
              // utility) so the label|value 2-column layout is guaranteed even
              // if Tailwind ever fails to emit that one arbitrary class.
              style={{ gridTemplateColumns: "2fr 1fr" }}
            >
              <span className="text-[13px] text-[var(--muted-foreground)]">
                {row.label}
              </span>
              {row.note ? (
                <span className="text-[13px] font-medium text-[var(--destructive)]">
                  {row.note}
                </span>
              ) : (
                <span
                  className={cn(
                    "text-sm",
                    row.value === null
                      ? "text-[var(--muted-foreground)]"
                      : "font-medium text-[var(--foreground)]",
                  )}
                >
                  {row.value ?? "—"}
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

const STAT_TONE: Record<"green" | "amber" | "blue", string> = {
  green: "bg-[var(--success-soft)] text-[var(--success)]",
  amber: "bg-[var(--warning-soft)] text-[var(--warning)]",
  blue: "bg-[var(--info-soft)] text-[var(--info)]",
};

export function StatPill({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: number;
  hint?: string;
  tone: "green" | "amber" | "blue";
}) {
  return (
    <div
      className={cn(
        "min-w-[72px] rounded-xl px-3 py-1.5 text-center",
        STAT_TONE[tone],
      )}
    >
      <div className="text-base font-semibold leading-tight tabular-nums">
        {value}
        {hint && (
          <span className="text-[11px] font-medium ml-0.5 opacity-70">
            {hint}
          </span>
        )}
      </div>
      <div className="text-[11px] font-medium leading-tight">
        {label}
      </div>
    </div>
  );
}
