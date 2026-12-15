"use client";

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
      <div className="space-y-3">
        <div className="h-32 rounded-lg border border-[var(--border)] animate-pulse bg-[var(--muted)]" />
        <div className="h-64 rounded-lg border border-[var(--border)] animate-pulse bg-[var(--muted)]" />
      </div>
    );
  }

  if (decrypted.error) {
    return <ErrorState error={decrypted.error} />;
  }

  if (!decrypted.data) return null;

  const toggle = (
    <div className="inline-flex rounded-lg border border-[var(--border)] p-0.5 bg-[var(--muted)]/40">
      {hasMerged && (
        <button
          type="button"
          onClick={() => setPreferredTab("merged")}
          className={
            tab === "merged"
              ? "px-4 py-1.5 text-xs font-semibold rounded-md bg-violet-600 text-white shadow-sm"
              : "px-4 py-1.5 text-xs font-semibold rounded-md text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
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
              ? "px-4 py-1.5 text-xs font-semibold rounded-md bg-amber-600 text-white shadow-sm"
              : "px-4 py-1.5 text-xs font-semibold rounded-md text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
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
            ? "px-4 py-1.5 text-xs font-semibold rounded-md bg-blue-600 text-white shadow-sm"
            : "px-4 py-1.5 text-xs font-semibold rounded-md text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-40 disabled:cursor-not-allowed"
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
