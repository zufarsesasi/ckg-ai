import { useState } from "react";
import { ErrorState } from "@/components/common/error-state";
import { AsikSourceDetail } from "./asik-source-detail";
import { MergedDataDetail } from "./merged-data-detail";
import { EpusToAsikDetail } from "./epus-to-asik-detail";
import { useDecryptedPatient } from "@/features/patients/use-patients";
import type { RawSource } from "@/features/patients/raw-patient";

type Tab = "merged" | "epus-to-asik" | RawSource;

type Props = {
  patientId: string;
  fallbackName: string;
  fallbackNik: string;
  hasAsik: boolean;
  hasEpus: boolean;
  hasSimpus: boolean;
  hasMerged: boolean;
};

export function ScrapedDataToggle({
  patientId,
  fallbackName,
  fallbackNik,
  hasAsik,
  hasEpus,
  hasSimpus,
  hasMerged,
}: Props) {
  // The "SIMPUS → ASIK" preview is only meaningful for source-only patients (no
  // real ASIK record yet). Matched patients use the merge instead; asik-only have
  // nothing to convert from.
  const showEpusToAsik = (hasEpus || hasSimpus) && !hasAsik;

  const defaultTab: Tab = hasMerged
    ? "merged"
    : showEpusToAsik
      ? "epus-to-asik"
      : "asik";

  const [preferredTab, setPreferredTab] = useState<Tab>(defaultTab);

  const isPreferredAvailable =
    (preferredTab === "merged" && hasMerged) ||
    (preferredTab === "epus-to-asik" && showEpusToAsik) ||
    (preferredTab === "asik" && hasAsik);
  const tab: Tab = isPreferredAvailable ? preferredTab : defaultTab;

  const decrypted = useDecryptedPatient(
    patientId,
    hasAsik || hasEpus || hasSimpus || hasMerged,
  );

  if (!hasAsik && !hasEpus && !hasSimpus && !hasMerged) {
    return (
      <p className="text-sm text-[var(--muted-foreground)]">
        Tidak ada data hasil scrape.
      </p>
    );
  }

  if (decrypted.isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-32 animate-pulse rounded-2xl bg-[var(--muted)]" />
        <div className="h-64 animate-pulse rounded-2xl bg-[var(--muted)]" />
      </div>
    );
  }

  if (decrypted.error) {
    return <ErrorState error={decrypted.error} />;
  }

  if (!decrypted.data) return null;

  const toggle = (
    <div className="inline-flex items-center rounded-[10px] bg-[var(--secondary)]/70 p-0.5">
      {hasMerged && (
        <button
          type="button"
          onClick={() => setPreferredTab("merged")}
          className={
            tab === "merged"
              ? "inline-flex h-8 items-center whitespace-nowrap rounded-[8px] bg-[var(--card)] px-3 text-[13px] font-medium text-[var(--foreground)] shadow-[0_1px_3px_rgb(0_0_0/0.1),0_0_0_0.5px_rgb(0_0_0/0.04)] transition-all duration-150"
              : "inline-flex h-8 items-center whitespace-nowrap rounded-[8px] px-3 text-[13px] font-medium text-[var(--muted-foreground)] transition-all duration-150 hover:text-[var(--foreground)]"
          }
        >
          Tergabung
        </button>
      )}
      {showEpusToAsik && (
        <button
          type="button"
          onClick={() => setPreferredTab("epus-to-asik")}
          className={
            tab === "epus-to-asik"
              ? "inline-flex h-8 items-center whitespace-nowrap rounded-[8px] bg-[var(--card)] px-3 text-[13px] font-medium text-[var(--foreground)] shadow-[0_1px_3px_rgb(0_0_0/0.1),0_0_0_0.5px_rgb(0_0_0/0.04)] transition-all duration-150"
              : "inline-flex h-8 items-center whitespace-nowrap rounded-[8px] px-3 text-[13px] font-medium text-[var(--muted-foreground)] transition-all duration-150 hover:text-[var(--foreground)]"
          }
        >
          SIMPUS → ASIK
        </button>
      )}
      <button
        type="button"
        onClick={() => setPreferredTab("asik")}
        disabled={!hasAsik}
        className={
          tab === "asik"
            ? "inline-flex h-8 items-center whitespace-nowrap rounded-[8px] bg-[var(--card)] px-3 text-[13px] font-medium text-[var(--foreground)] shadow-[0_1px_3px_rgb(0_0_0/0.1),0_0_0_0.5px_rgb(0_0_0/0.04)] transition-all duration-150"
            : "inline-flex h-8 items-center whitespace-nowrap rounded-[8px] px-3 text-[13px] font-medium text-[var(--muted-foreground)] transition-all duration-150 hover:text-[var(--foreground)] disabled:cursor-not-allowed disabled:opacity-40"
        }
      >
        ASIK
      </button>
    </div>
  );

  if (tab === "merged") {
    return (
      <MergedDataDetail
        rawData={decrypted.data.merged_data}
        fallbackName={fallbackName}
        fallbackNik={fallbackNik}
        filterDate={decrypted.data.filter_date}
        mergedAt={decrypted.data.merged_at}
        rightSlot={toggle}
      />
    );
  }

  if (tab === "epus-to-asik") {
    return (
      <EpusToAsikDetail
        patientId={patientId}
        fallbackName={fallbackName}
        fallbackNik={fallbackNik}
        filterDate={decrypted.data.filter_date}
        rightSlot={toggle}
      />
    );
  }

  return (
    <AsikSourceDetail
      rawData={decrypted.data.scraped_asik_data}
      fallbackName={fallbackName}
      fallbackNik={fallbackNik}
      filterDate={decrypted.data.filter_date}
      rightSlot={toggle}
    />
  );
}
