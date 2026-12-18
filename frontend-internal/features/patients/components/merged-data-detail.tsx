import { useMemo } from "react";
import { format, parseISO } from "date-fns";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import {
  countSectionStats,
  countTotalStats,
  findMergedIdentity,
  parseMergedPatient,
  type MergedSection,
  type MergedSubSection,
} from "@/features/patients/merged-patient";
import { MergedDataRow } from "./merged-data-row";

export function MergedDataDetail({
  rawData,
  fallbackName,
  fallbackNik,
  filterDate,
  mergedAt,
  rightSlot,
}: {
  rawData: unknown;
  fallbackName: string;
  fallbackNik: string;
  filterDate: string;
  mergedAt: string | null;
  rightSlot?: React.ReactNode;
}) {
  const merged = useMemo(() => parseMergedPatient(rawData), [rawData]);

  if (!merged) {
    return (
      <Card>
        <CardContent className="py-8 text-center sm:py-8 text-sm text-[var(--muted-foreground)]">
          Merged data tidak tersedia atau format tidak dikenali.
        </CardContent>
      </Card>
    );
  }

  const name =
    findMergedIdentity(merged, "Nama") || fallbackName || "(Tanpa Nama)";
  const nik = merged.nik || fallbackNik || "";
  const dob = findMergedIdentity(merged, "Tanggal lahir");
  const age = findMergedIdentity(merged, "Umur");
  const total = countTotalStats(merged);
  const mergedAtDisplay = mergedAt
    ? format(parseISO(mergedAt), "yyyy-MM-dd HH:mm")
    : null;

  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="pt-5 sm:pt-6">
          <div className="flex items-start justify-between flex-wrap gap-4">
            <div>
              <div className="flex items-center gap-2 mb-1 flex-wrap">
                <h2 className="text-[22px] font-semibold tracking-[-0.022em] text-[var(--foreground)]">
                  {name}
                </h2>
                <Badge variant="default">
                  ASIK + SIMPUS
                </Badge>
              </div>
              {nik && (
                <div className="mt-1 font-mono text-[13px] tabular-nums text-[var(--muted-foreground)]">
                  NIK: {nik}
                </div>
              )}
              {dob && (
                <div className="text-[13px] tabular-nums text-[var(--muted-foreground)]">
                  Tgl Lahir: {dob}
                </div>
              )}
              {age && (
                <div className="text-[13px] tabular-nums text-[var(--muted-foreground)]">
                  Umur: {age}
                </div>
              )}
              <div className="mt-3 space-y-0.5">
                {filterDate && (
                  <div className="text-xs tabular-nums text-[var(--muted-foreground)]">
                    Tanggal kunjungan: {filterDate}
                  </div>
                )}
                {mergedAtDisplay && (
                  <div className="text-xs tabular-nums text-[var(--muted-foreground)]">
                    Digabung: {mergedAtDisplay}
                  </div>
                )}
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0 flex-wrap">
              <StatPill label="Sesuai" value={total.green} tone="green" />
              <StatPill
                label="Terisi Salah Satu"
                value={total.yellow}
                tone="yellow"
              />
              <StatPill label="Perlu Dicek" value={total.red} tone="red" />
              {rightSlot}
            </div>
          </div>
        </CardContent>
      </Card>

      {merged.sections.length === 0 && (
        <Card>
          <CardContent className="py-8 text-center sm:py-8 text-sm text-[var(--muted-foreground)]">
            Tidak ada section pada data merged.
          </CardContent>
        </Card>
      )}

      {merged.sections.map((section) => (
        <SectionCard key={section.key} section={section} />
      ))}
    </div>
  );
}

function SectionCard({ section }: { section: MergedSection }) {
  const stats = countSectionStats(section.items);
  // Render flat layout when the section has exactly one sub-section AND that
  // sub-section is `lainnya` — same UX as before. Otherwise group into
  // sub-section cards mirroring ASIK PROD's paket UI.
  const hasMeaningfulGroups =
    section.subSections.length > 1 ||
    (section.subSections.length === 1 &&
      section.subSections[0].key !== "lainnya" &&
      section.subSections[0].key !== "identitas_pasien");

  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b border-[var(--hairline)] px-5 py-4 sm:px-6">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <h3 className="text-[15px] font-semibold text-[var(--foreground)]">
            {section.label}
          </h3>
          <div className="flex items-center gap-1.5 flex-wrap">
            {stats.red > 0 && (
              <Pill label={`${stats.red} perlu dicek`} tone="red" />
            )}
            {stats.yellow > 0 && (
              <Pill label={`${stats.yellow} Terisi Salah Satu`} tone="yellow" />
            )}
            {stats.green > 0 && (
              <Pill label={`${stats.green} sesuai`} tone="green" />
            )}
          </div>
        </div>
      </CardHeader>
      <div>
        {hasMeaningfulGroups
          ? section.subSections.map((sub) => (
              <SubSectionBlock
                key={`${section.key}-${sub.key}`}
                section={section}
                sub={sub}
              />
            ))
          : section.items.map((item, idx) => (
              <MergedDataRow
                key={`${section.key}-${idx}`}
                item={item}
                isLast={idx === section.items.length - 1}
              />
            ))}
      </div>
    </Card>
  );
}

function SubSectionBlock({
  section,
  sub,
}: {
  section: MergedSection;
  sub: MergedSubSection;
}) {
  const stats = countSectionStats(sub.items);
  const filled = sub.items.filter(
    (i) => i.merged_value !== null && i.merged_value !== "" && i.merged_value !== "-",
  ).length;
  return (
    <div className="border-b border-[var(--hairline)] last:border-b-0">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[var(--muted)]/60 px-5 py-2 sm:px-6">
        <h4 className="text-[13px] font-semibold text-[var(--foreground)]">
          {sub.label}
        </h4>
        <div className="flex items-center gap-1.5 flex-wrap">
          <Pill
            label={`${filled} / ${sub.items.length} terisi`}
            tone={
              filled === sub.items.length
                ? "green"
                : filled === 0
                  ? "red"
                  : "yellow"
            }
          />
          {stats.red > 0 && <Pill label={`${stats.red} perlu dicek`} tone="red" />}
        </div>
      </div>
      <div>
        {sub.items.map((item, idx) => (
          <MergedDataRow
            key={`${section.key}-${sub.key}-${idx}`}
            item={item}
            isLast={idx === sub.items.length - 1}
          />
        ))}
      </div>
    </div>
  );
}

const PILL_TONE: Record<
  "green" | "yellow" | "red",
  "success" | "warning" | "destructive"
> = {
  green: "success",
  yellow: "warning",
  red: "destructive",
};

function Pill({
  label,
  tone,
}: {
  label: string;
  tone: "green" | "yellow" | "red";
}) {
  return (
    <Badge variant={PILL_TONE[tone]} className="tabular-nums">
      {label}
    </Badge>
  );
}

const STAT_PILL_TONE: Record<"green" | "yellow" | "red", string> = {
  green: "bg-[var(--success-soft)] text-[var(--success)]",
  yellow: "bg-[var(--warning-soft)] text-[var(--warning)]",
  red: "bg-[var(--destructive-soft)] text-[var(--destructive)]",
};

function StatPill({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: "green" | "yellow" | "red";
}) {
  return (
    <div
      className={cn(
        "min-w-[64px] rounded-xl px-3 py-1.5 text-center",
        STAT_PILL_TONE[tone],
      )}
    >
      <div className="text-base font-semibold leading-tight tabular-nums">{value}</div>
      <div className="text-[11px] font-medium leading-tight">
        {label}
      </div>
    </div>
  );
}
