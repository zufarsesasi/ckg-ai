import { useNavigate, useParams } from "react-router";
import { Upload, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { PatientActionBar } from "@/components/patients/patient-action-bar";
import { PatientDetail } from "@/features/patients/components/patient-detail";
import { usePatient } from "@/features/patients/use-patients";
import { useStartCreateAsik, useStartSyncAsik } from "@/lib/hooks/use-sync";
import { asApiError } from "@/lib/api/client";
import { useCanManage } from "@/lib/hooks/use-is-admin";

export default function PatientDetailPage() {
  const { id } = useParams() as { id: string };
  const patient = usePatient(id);
  const navigate = useNavigate();
  const startSync = useStartSyncAsik();
  const startCreate = useStartCreateAsik();
  const canManage = useCanManage();

  const handleSyncAsik = async () => {
    try {
      const job = await startSync.mutateAsync({ patientId: id });
      toast.success("Sync ASIK dimulai");
      navigate(`/sync-jobs/${job.id}`);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  const handleCreateAsik = async () => {
    try {
      const job = await startCreate.mutateAsync({ patientId: id });
      toast.success("Pendaftaran ke ASIK dimulai");
      navigate(`/sync-jobs/${job.id}`);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  const p = patient.data;
  // Sync requires matched + AI-merged data. The EPUS-only fallback is disabled by
  // scope (kept behind this flag so it can be restored later; mirrors the backend
  // ALLOW_EPUS_ONLY_SYNC in tasks/sync.py).
  const ALLOW_EPUS_ONLY_SYNC = false;
  const canSync =
    !!p &&
    (p.has_merged_data ||
      (ALLOW_EPUS_ONLY_SYNC && p.match_status === "epus_only" && p.has_epus_data));
  // Create-in-ASIK: an epus_only + Tandai-CKG patient not yet in ASIK (no merged
  // data, never registered — asik_synced_at is stamped by a create). Registers them into ASIK from scratch, then fills — same job/log UI as
  // sync. Backend re-validates; it also needs a default alamat on the puskesmas.
  const canCreate =
    !!p &&
    p.match_status === "epus_only" &&
    p.epus_tandai_ckg === true &&
    (p.has_epus_data || p.has_simpus_data) &&
    !p.has_merged_data &&
    !p.asik_synced_at;

  return (
    <PatientDetail
      id={id}
      actions={
        // Read-only roles (prod admin, puskesmas staff) get no action bar.
        p && canManage ? (
          <>
            <PatientActionBar patient={p} />
            {canSync && (
              <Button
                size="sm"
                onClick={handleSyncAsik}
                disabled={startSync.isPending}
                title={
                  p.has_merged_data
                    ? "Sync merged_data ke ASIK"
                    : "Sync data SIMPUS-saja (dikonversi otomatis ke bentuk ASIK) ke ASIK"
                }
              >
                <Upload className="h-4 w-4" />
                Sync data ASIK
              </Button>
            )}
            {canCreate && (
              <Button
                size="sm"
                onClick={handleCreateAsik}
                disabled={startCreate.isPending}
                title="Daftarkan pasien ini ke ASIK dari awal, lalu isi pemeriksaannya"
              >
                <UserPlus className="h-4 w-4" />
                Daftarkan ke ASIK
              </Button>
            )}
          </>
        ) : null
      }
    />
  );
}
