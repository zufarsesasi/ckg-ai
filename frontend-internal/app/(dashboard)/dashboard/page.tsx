import { useState } from "react";
import { PageHeader } from "@/components/common/page-header";
import { StatCard } from "@/components/common/stat-card";
import { useMe } from "@/lib/hooks/use-auth";
import { usePuskesmasList } from "@/lib/hooks/use-puskesmas";
import { useUsersList } from "@/lib/hooks/use-users";
import { useLlmConfigsList } from "@/lib/hooks/use-llm";
import { useCapacityStats } from "@/lib/hooks/use-stats";
import { ImplausibleCard } from "@/features/patients/components/implausible-notice";

const ONE = { page: 1, size: 1 };
const WINDOWS = [7, 30, 90] as const;

function fmt(n: number | null | undefined, decimals = 0): string {
  if (n == null) return "—";
  return n.toFixed(decimals);
}

export default function DashboardPage() {
  const me = useMe();
  const puskesmas = usePuskesmasList(ONE);
  const users = useUsersList(ONE);
  const configs = useLlmConfigsList(ONE);
  const [windowDays, setWindowDays] = useState<7 | 30 | 90>(30);
  const stats = useCapacityStats(windowDays);

  const scrape = stats.data?.scrape;
  const merge = stats.data?.merge;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description={`Selamat datang kembali${me.data ? `, ${me.data.full_name}` : ""}.`}
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <StatCard
          title="Puskesmas"
          value={puskesmas.isLoading ? undefined : puskesmas.data?.total ?? 0}
          loading={puskesmas.isLoading}
        />
        <StatCard
          title="Pengguna"
          value={users.isLoading ? undefined : users.data?.total ?? 0}
          loading={users.isLoading}
        />
        <StatCard
          title="Konfigurasi LLM"
          value={configs.isLoading ? undefined : configs.data?.total ?? 0}
          loading={configs.isLoading}
        />
      </div>

      <ImplausibleCard />

      <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
        <h2 className="text-[20px] font-semibold tracking-[-0.022em]">
          Rata-rata Sumber Daya
        </h2>
        <div className="inline-flex h-9 items-center rounded-[10px] bg-[var(--secondary)]/70 p-0.5">
          {WINDOWS.map((w) => (
            <button
              key={w}
              onClick={() => setWindowDays(w)}
              className={`inline-flex h-full items-center rounded-[8px] px-3 text-[13px] font-medium tabular-nums transition-all duration-150 ${
                windowDays === w
                  ? "bg-[var(--card)] text-[var(--foreground)] shadow-[0_1px_3px_rgb(0_0_0/0.1),0_0_0_0.5px_rgb(0_0_0/0.04)]"
                  : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              }`}
            >
              {w}d
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-3">
        <h3 className="text-[13px] font-medium text-[var(--muted-foreground)]">
          Job Scrape
        </h3>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <StatCard
            title="Rata-rata CPU per scrape"
            value={scrape?.cpu_avg_pct != null ? `${fmt(scrape.cpu_avg_pct, 1)}%` : undefined}
            subtext={
              scrape?.cpu_peak_pct != null
                ? `puncak ${fmt(scrape.cpu_peak_pct, 1)}% • ${scrape.sample_size} job`
                : undefined
            }
            loading={stats.isLoading}
          />
          <StatCard
            title="Rata-rata RAM per scrape"
            value={scrape?.mem_avg_mb != null ? `${fmt(scrape.mem_avg_mb, 0)} MB` : undefined}
            subtext={
              scrape?.mem_peak_mb != null
                ? `puncak ${fmt(scrape.mem_peak_mb, 0)} MB`
                : undefined
            }
            loading={stats.isLoading}
          />
          <StatCard
            title="Rata-rata durasi per pasien"
            value={
              scrape?.avg_duration_per_patient_sec != null
                ? `${fmt(scrape.avg_duration_per_patient_sec, 2)}s`
                : undefined
            }
            subtext={
              scrape?.total_patients != null
                ? `${scrape.total_patients.toLocaleString()} pasien`
                : undefined
            }
            loading={stats.isLoading}
          />
        </div>
      </div>

      <div className="space-y-3">
        <h3 className="text-[13px] font-medium text-[var(--muted-foreground)]">
          Job Merge
        </h3>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <StatCard
            title="Rata-rata CPU & RAM per merge"
            value={
              merge?.cpu_avg_pct != null && merge?.mem_avg_mb != null
                ? `${fmt(merge.cpu_avg_pct, 1)}% · ${fmt(merge.mem_avg_mb, 0)} MB`
                : undefined
            }
            subtext={
              merge?.cpu_peak_pct != null && merge?.mem_peak_mb != null
                ? `puncak ${fmt(merge.cpu_peak_pct, 1)}% · ${fmt(merge.mem_peak_mb, 0)} MB • ${merge.sample_size} job`
                : undefined
            }
            loading={stats.isLoading}
          />
          <StatCard
            title="Biaya LLM per kecocokan"
            value={
              merge?.avg_llm_cost_per_patient_usd != null
                ? `$${merge.avg_llm_cost_per_patient_usd.toFixed(6)}`
                : undefined
            }
            subtext={
              // Merge runs without an LLM by default (MERGE_USE_LLM=false,
              // CLAUDE.md §9): the cost is then $0, so say why.
              merge?.total_llm_cost_usd != null
                ? `total $${merge.total_llm_cost_usd.toFixed(4)} · $0 bila merge tanpa LLM (bawaan)`
                : "Merge tanpa LLM (bawaan): tanpa biaya"
            }
            loading={stats.isLoading}
          />
          <StatCard
            title="Rata-rata durasi per pasien"
            value={
              merge?.avg_duration_per_patient_sec != null
                ? `${fmt(merge.avg_duration_per_patient_sec, 2)}s`
                : undefined
            }
            subtext={
              merge?.total_patients != null
                ? `${merge.total_patients.toLocaleString()} pasien`
                : undefined
            }
            loading={stats.isLoading}
          />
        </div>
      </div>
    </div>
  );
}
