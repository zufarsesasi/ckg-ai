import { Link } from "react-router";
import { format, parseISO } from "date-fns";
import { AlertTriangle, Info } from "lucide-react";
import { useAccountKind } from "@/lib/hooks/use-auth";
import type { Patient } from "@/features/patients/types";

// Patient detail, "Hanya SIMPUS" only: why the patient is not (yet) registered
// in ASIK. The sentence comes from the backend (app/services/create_skip_reason.py),
// computed on read from the same gates the daily CREATE step applies.

// Codes a petugas fixes on one of their own settings pages.
const FIX_PAGE: Record<string, { to: string; label: string }> = {
  jadwal_mati: { to: "/jadwal-otomatis", label: "Buka Jadwal Otomatis" },
  isi_asik_mati: { to: "/jadwal-otomatis", label: "Buka Jadwal Otomatis" },
  daftar_baru_mati: { to: "/jadwal-otomatis", label: "Buka Jadwal Otomatis" },
  alamat_kosong: { to: "/jadwal-otomatis", label: "Buka Jadwal Otomatis" },
  kredensial_kosong: { to: "/kredensial-asik", label: "Buka Kredensial ASIK" },
  login_dijeda: { to: "/kredensial-asik", label: "Buka Kredensial ASIK" },
};

// Nothing to fix: registered already, or registered at the next run.
const CALM = new Set(["terdaftar_menunggu_baca", "menunggu_jadwal"]);

const yaTidak = (v: boolean | null | undefined) => (v ? "Ya" : "Tidak");

export function AsikStatusNotice({ p }: { p: Patient }) {
  const kind = useAccountKind();
  if (p.match_status !== "epus_only" || !p.asik_status) return null;
  const calm = CALM.has(p.asik_status);
  const fix = kind === "user" ? FIX_PAGE[p.asik_status] : undefined;
  const Icon = calm ? Info : AlertTriangle;

  return (
    <div
      className={
        calm
          ? "flex items-start gap-3 rounded-xl bg-[var(--info-soft)] px-4 py-3"
          : "flex items-start gap-3 rounded-xl bg-[var(--warning-soft)] px-4 py-3"
      }
    >
      <Icon
        className={
          calm
            ? "mt-0.5 h-4 w-4 shrink-0 text-[var(--info)]"
            : "mt-0.5 h-4 w-4 shrink-0 text-[var(--warning)]"
        }
      />
      <div className="space-y-2">
        <p className="text-[13px]">
          {p.asik_status_alasan}
          {fix && (
            <>
              {" "}
              <Link
                to={fix.to}
                className="font-medium text-[var(--primary)] hover:underline"
              >
                {fix.label}
              </Link>
            </>
          )}
        </p>
        <dl className="flex flex-wrap gap-x-6 gap-y-1 text-[13px] text-[var(--muted-foreground)]">
          <div className="flex gap-1">
            <dt>Tanda CKG:</dt>
            <dd>{yaTidak(p.epus_tandai_ckg)}</dd>
          </div>
          <div className="flex gap-1">
            <dt>Perlu data wali:</dt>
            <dd>{yaTidak(p.asik_perlu_wali)}</dd>
          </div>
          <div className="flex gap-1">
            <dt>Terkirim ke ASIK:</dt>
            <dd className="tabular-nums">
              {p.asik_synced_at
                ? format(parseISO(p.asik_synced_at), "yyyy-MM-dd")
                : "Belum"}
            </dd>
          </div>
        </dl>
      </div>
    </div>
  );
}
