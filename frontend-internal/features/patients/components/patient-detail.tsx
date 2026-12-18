import { Link } from "react-router";
import type { ReactNode } from "react";
import { ArrowLeft } from "lucide-react";
import { ErrorState } from "@/components/common/error-state";
import { Button } from "@/components/ui/button";
import { usePuskesmas } from "@/lib/hooks/use-puskesmas";
import { usePatient } from "@/features/patients/use-patients";
import { AsikStatusNotice } from "./asik-status-notice";
import { ImplausiblePatientNotice } from "./implausible-notice";
import { ScrapedDataToggle } from "./scraped-data-toggle";

// Patient detail shell. `actions` is the top-bar slot: the page passes the
// Rescrape/Merge action bar + Sync button only for internal admins
// (useCanManage); read-only roles get nothing.
export function PatientDetail({
  id,
  actions,
}: {
  id: string;
  actions?: ReactNode;
}) {
  const patient = usePatient(id);
  const puskesmas = usePuskesmas(patient.data?.puskesmas_id);

  if (patient.error) return <ErrorState error={patient.error} />;

  const p = patient.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button variant="ghost" size="sm" asChild className="h-8 -ml-2 px-2">
          <Link to="/patients">
            <ArrowLeft className="h-4 w-4" />
            Kembali
          </Link>
        </Button>
        <div className="flex flex-wrap items-center justify-end gap-3">
          {actions}
          {p && puskesmas.data && (
            <div className="text-[13px] text-[var(--muted-foreground)]">
              <span className="font-medium text-[var(--foreground)]">
                {puskesmas.data.name}
              </span>
              {" • "}
              <span className="tabular-nums">{p.filter_date}</span>
            </div>
          )}
        </div>
      </div>

      {!p && (
        <div className="space-y-4">
          <div className="h-32 animate-pulse rounded-2xl bg-[var(--muted)]" />
        </div>
      )}

      {p?.implausible_fields && p.implausible_fields.length > 0 && (
        <ImplausiblePatientNotice fields={p.implausible_fields} />
      )}

      {p && <AsikStatusNotice p={p} />}

      {p && (
        <ScrapedDataToggle
          patientId={id}
          fallbackName={p.nama}
          fallbackNik={p.nik}
          hasAsik={p.has_asik_data}
          hasEpus={p.has_epus_data}
          hasSimpus={p.has_simpus_data}
          hasMerged={p.has_merged_data}
        />
      )}
    </div>
  );
}
