"use client";

import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  cancelSyncJob,
  getSyncJob,
  getSyncJobLog,
  startCreateAsik,
  startSyncAsik,
} from "@/lib/api/sync";
import type { Page } from "@/features/patients/types";
import type { SyncJob } from "@/features/sync/types";
import { syncKeys } from "@/features/sync/use-sync-jobs";

export function useSyncJobLog(
  jobId: string | undefined,
  enabled = true,
  tail = 500,
) {
  return useQuery({
    queryKey: jobId ? syncKeys.log(jobId, tail) : ["sync", "log", "noop"],
    queryFn: () => getSyncJobLog(jobId!, tail),
    enabled: !!jobId && enabled,
    staleTime: Infinity,
  });
}

export function useSyncJob(jobId: string | undefined) {
  return useQuery({
    queryKey: jobId ? syncKeys.detail(jobId) : ["sync", "detail", "noop"],
    queryFn: () => getSyncJob(jobId!),
    enabled: !!jobId,
  });
}

export function useStartSyncAsik() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ patientId, headless = true }: { patientId: string; headless?: boolean }) =>
      startSyncAsik(patientId, headless),
    onSuccess: (job) => {
      qc.setQueryData(syncKeys.detail(job.id), job);
      qc.setQueriesData<Page<SyncJob>>(
        { queryKey: syncKeys.lists() },
        (old) =>
          old
            ? { ...old, items: [job, ...old.items], total: old.total + 1 }
            : old,
      );
    },
  });
}

export function useStartCreateAsik() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ patientId, headless = true }: { patientId: string; headless?: boolean }) =>
      startCreateAsik(patientId, headless),
    onSuccess: (job) => {
      qc.setQueryData(syncKeys.detail(job.id), job);
      qc.setQueriesData<Page<SyncJob>>(
        { queryKey: syncKeys.lists() },
        (old) =>
          old
            ? { ...old, items: [job, ...old.items], total: old.total + 1 }
            : old,
      );
    },
  });
}

export function useCancelSyncJob() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => cancelSyncJob(jobId),
    onSuccess: (job) => {
      qc.setQueryData(syncKeys.detail(job.id), job);
      qc.setQueriesData<Page<SyncJob>>(
        { queryKey: syncKeys.lists() },
        (old) =>
          old
            ? {
                ...old,
                items: old.items.map((j) => (j.id === job.id ? job : j)),
              }
            : old,
      );
    },
  });
}
