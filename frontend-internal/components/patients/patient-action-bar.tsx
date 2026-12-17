import { useNavigate } from "react-router";
import { GitMerge, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { asApiError } from "@/lib/api/client";
import { useStartPatientMerge } from "@/lib/hooks/use-merge";
import { useStartPatientScrape } from "@/lib/hooks/use-scrape";
import type { Patient } from "@/features/patients/types";

export function PatientActionBar({ patient }: { patient: Patient }) {
  const navigate = useNavigate();
  const startScrape = useStartPatientScrape(patient.id);
  const startMerge = useStartPatientMerge(patient.id);

  const canMerge =
    patient.has_asik_data && (patient.has_epus_data || patient.has_simpus_data);

  const onMerge = async () => {
    try {
      const job = await startMerge.mutateAsync();
      toast.success("Merge dimulai");
      navigate(`/merge-with-ai/${job.id}`);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  const onRescrapeAsik = async () => {
    try {
      const job = await startScrape.mutateAsync({ kind: "asik" });
      toast.success("Scrape ulang ASIK dimulai");
      navigate(`/scrape-jobs/${job.id}`);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button
        size="sm"
        variant="outline"
        onClick={onRescrapeAsik}
        disabled={startScrape.isPending}
        title="Scrape ulang data ASIK pasien ini berdasarkan NIK"
      >
        <RefreshCw className="h-4 w-4" />
        Scrape ulang ASIK
      </Button>
      <Button
        size="sm"
        variant="default"
        onClick={onMerge}
        disabled={!canMerge || startMerge.isPending}
        title={canMerge ? "Gabungkan ulang data SIMPUS dan ASIK pasien ini" : "Butuh data ASIK dan kunjungan SIMPUS sebelum digabungkan"}
      >
        <GitMerge className="h-4 w-4" />
        Gabungkan ulang
      </Button>
    </div>
  );
}
