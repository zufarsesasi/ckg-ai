import { Link, useNavigate } from "react-router";
import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { usePatientsList } from "@/features/patients/use-patients";
import { usePatientsListStore } from "@/features/patients/patients-list-store";
import type { ImplausibleField } from "@/features/patients/types";

// Patients whose merge found a SIMPUS value outside the numeric bounds
// (backend app/services/plausibility.py). The backend scopes the list: a
// petugas only ever sees their own puskesmas.

export function fmtNum(n: number): string {
  return Number.isInteger(n) ? String(n) : String(n).replace(".", ",");
}

export function describeFields(fields: ImplausibleField[] | null | undefined): string {
  return (fields ?? [])
    .map((f) => `${f.field} (wajar ${fmtNum(f.lo)}–${fmtNum(f.hi)})`)
    .join(", ");
}

/** Banner above the patient list: count + a toggle that filters the list. */
export function ImplausibleBanner({ puskesmasId }: { puskesmasId?: string }) {
  const implausibleOnly = usePatientsListStore((s) => s.implausibleOnly);
  const setImplausibleOnly = usePatientsListStore((s) => s.setImplausibleOnly);
  const count = usePatientsList({
    page: 1,
    size: 1,
    implausible: true,
    puskesmas_id: puskesmasId,
  });
  const total = count.data?.total ?? 0;
  if (!implausibleOnly && total === 0) return null;

  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl bg-[var(--warning-soft)] px-4 py-3">
      <AlertTriangle className="h-4 w-4 shrink-0 text-[var(--warning)]" />
      <p className="flex-1 text-[13px]">
        {implausibleOnly
          ? "Menampilkan pasien dengan nilai SIMPUS di luar batas wajar (semua tanggal)."
          : `${total.toLocaleString()} pasien punya nilai SIMPUS di luar batas wajar. Nilai itu tidak dikirim ke ASIK.`}
      </p>
      <Button
        variant="ghost"
        size="sm"
        onClick={() => setImplausibleOnly(!implausibleOnly)}
      >
        {implausibleOnly ? "Tampilkan semua pasien" : "Lihat pasien"}
      </Button>
    </div>
  );
}

/** Patient detail: which SIMPUS values were held back, and what happens next.
 *  Shown for merged AND created patients (a created one has no merged rows
 *  to mark, so this is its only warning). */
export function ImplausiblePatientNotice({ fields }: { fields: ImplausibleField[] }) {
  return (
    <div className="flex items-start gap-3 rounded-xl bg-[var(--warning-soft)] px-4 py-3">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--warning)]" />
      <p className="text-[13px]">
        Nilai SIMPUS di luar batas wajar: {describeFields(fields)}. Nilai ini tidak
        dikirim ke ASIK. Kalau ASIK punya nilai yang wajar, nilai ASIK yang dipakai;
        kalau tidak, form yang mewajibkannya ditahan. Perbaiki datanya di SIMPUS.
      </p>
    </div>
  );
}

/** Dashboard card: the latest flagged patients across all puskesmas. */
export function ImplausibleCard() {
  const navigate = useNavigate();
  const setImplausibleOnly = usePatientsListStore((s) => s.setImplausibleOnly);
  const list = usePatientsList({ page: 1, size: 5, implausible: true });
  const total = list.data?.total ?? 0;

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-3 pb-2">
        <CardTitle className="flex items-center gap-2">
          {total > 0 && <AlertTriangle className="h-4 w-4 text-[var(--warning)]" />}
          Nilai di luar batas wajar
        </CardTitle>
        {total > 0 && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setImplausibleOnly(true);
              navigate("/patients");
            }}
          >
            Lihat semua ({total.toLocaleString()})
          </Button>
        )}
      </CardHeader>
      <CardContent>
        {list.isLoading ? (
          <p className="text-[13px] text-[var(--muted-foreground)]">Memuat…</p>
        ) : total === 0 ? (
          <p className="text-[13px] text-[var(--muted-foreground)]">
            Tidak ada nilai SIMPUS di luar batas wajar.
          </p>
        ) : (
          <ul className="divide-y divide-[var(--hairline)]">
            {list.data?.items.map((p) => (
              <li key={p.id} className="flex items-start justify-between gap-3 py-2.5">
                <div className="min-w-0">
                  <p className="text-sm font-medium">
                    {p.nama}{" "}
                    <span className="font-mono text-[13px] font-normal text-[var(--muted-foreground)]">
                      {p.nik}
                    </span>
                  </p>
                  <p className="text-[13px] text-[var(--muted-foreground)]">
                    {describeFields(p.implausible_fields)}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <span className="text-[13px] tabular-nums text-[var(--muted-foreground)]">
                    {p.filter_date}
                  </span>
                  <Button variant="ghost" size="sm" asChild>
                    <Link to={`/patients/${p.id}`}>Buka</Link>
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
