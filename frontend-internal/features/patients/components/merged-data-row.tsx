import { useState } from "react";
import { ChevronRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import {
  formatMergedValue,
  formatRawValue,
  getItemStatus,
  isEmptyValue,
  STATUS_LABEL,
  type MergedItem,
  type MergedItemStatus,
} from "@/features/patients/merged-patient";

// Calm rows: a thin semantic accent bar on the left instead of a full-row
// fill, so a long form stays scannable without a wall of colour.
const ROW_BG: Record<MergedItemStatus, string> = {
  match: "shadow-[inset_3px_0_0_var(--success)] hover:bg-[var(--muted)]/60",
  same_answer: "shadow-[inset_3px_0_0_var(--success)] hover:bg-[var(--muted)]/60",
  both_empty: "hover:bg-[var(--muted)]/60",
  one_source: "shadow-[inset_3px_0_0_var(--warning)] hover:bg-[var(--muted)]/60",
  conflict: "bg-[var(--destructive-soft)]/60 shadow-[inset_3px_0_0_var(--destructive)] hover:bg-[var(--destructive-soft)]",
};

const STATUS_BADGE: Record<
  MergedItemStatus,
  "success" | "secondary" | "warning" | "destructive"
> = {
  match: "success",
  same_answer: "success",
  both_empty: "secondary",
  one_source: "warning",
  conflict: "destructive",
};

export function MergedDataRow({
  item,
  isLast,
}: {
  item: MergedItem;
  isLast: boolean;
}) {
  const [open, setOpen] = useState(false);
  const status = getItemStatus(item);
  const isSameMeaning = status === "same_answer";
  const value = formatMergedValue(item.merged_value);

  return (
    <div className={cn(!isLast && "border-b border-[var(--hairline)]")}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className={cn(
          "w-full text-left transition",
          ROW_BG[item.epus_implausible ? "conflict" : status],
        )}
      >
        <div className="flex cursor-pointer select-none items-start gap-2 px-5 py-3 sm:px-6">
          <div className="flex-1 min-w-0 text-sm leading-snug">
            <div>
              <span className="text-[var(--muted-foreground)]">
                {item.merged_key}
              </span>
              <span className="text-[var(--muted-foreground)]/40 mx-1">:</span>
              {value === null ? (
                <em className="text-sm font-normal not-italic text-[var(--muted-foreground)]">
                  tidak ada data
                </em>
              ) : (
                <span className="text-[var(--foreground)] font-medium">
                  {value}
                </span>
              )}
            </div>
            {isSameMeaning && (
              <div className="mt-1 text-xs font-medium text-[var(--success)]">
                Jawaban berbeda, makna sama.
              </div>
            )}
            {item.epus_implausible && (
              <div className="mt-1 text-xs font-medium text-[var(--destructive)]">
                Nilai SIMPUS di luar batas wajar —{" "}
                {value === null ? "tidak dikirim ke ASIK." : "memakai nilai ASIK."}
              </div>
            )}
          </div>
          <ChevronRight
            className={cn(
              "w-3.5 h-3.5 text-[var(--muted-foreground)] shrink-0 mt-1 transition-transform duration-150",
              open && "rotate-90",
            )}
          />
        </div>
      </button>

      {open && (
        <div className="px-5 pb-4 pt-1 sm:px-6">
          <div className="overflow-hidden rounded-xl bg-[var(--muted)]/60 text-sm">
            <div className="grid grid-cols-2 divide-x divide-[var(--hairline)]">
              <div className="p-3">
                <div className="mb-1 text-xs font-semibold text-[var(--info)]">
                  ASIK
                </div>
                {item.asik_question && (
                  <div className="mb-2 break-words text-xs leading-snug text-[var(--muted-foreground)]">
                    {item.asik_question}
                  </div>
                )}
                <div
                  className={cn(
                    "break-words",
                    isEmptyValue(item.asik_value)
                      ? "text-[var(--muted-foreground)]"
                      : "text-[var(--foreground)]",
                  )}
                >
                  {formatRawValue(item.asik_value)}
                </div>
              </div>
              <div className="p-3">
                <div className="mb-1 text-xs font-semibold text-[var(--success)]">
                  SIMPUS
                </div>
                {item.epus_question && (
                  <div className="mb-2 break-words text-xs leading-snug text-[var(--muted-foreground)]">
                    {item.epus_question}
                  </div>
                )}
                <div
                  className={cn(
                    "break-words",
                    isEmptyValue(item.epus_value)
                      ? "text-[var(--muted-foreground)]"
                      : "text-[var(--foreground)]",
                  )}
                >
                  {formatRawValue(item.epus_value)}
                </div>
              </div>
            </div>
            <div className="flex flex-wrap items-start gap-2 border-t border-[var(--hairline)] p-3">
              {item.epus_implausible ? (
                <Badge variant="destructive" className="shrink-0">
                  Di Luar Batas Wajar
                </Badge>
              ) : (
                <Badge variant={STATUS_BADGE[status]} className="shrink-0">
                  {STATUS_LABEL[status]}
                </Badge>
              )}
              {isSameMeaning && (
                <span className="text-xs text-[var(--success)]">
                  ASIK dan SIMPUS berisi jawaban berbeda, tetapi maknanya sama.
                </span>
              )}
              {item.reasoning && (
                <span className="text-xs text-[var(--muted-foreground)]">
                  {item.reasoning}
                </span>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
