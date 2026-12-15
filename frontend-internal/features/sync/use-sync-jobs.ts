"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { listSyncJobs, type SyncJobListQuery } from "./api";

export const syncKeys = {
  all: ["sync"] as const,
  lists: () => [...syncKeys.all, "list"] as const,
  list: (q: SyncJobListQuery) => [...syncKeys.lists(), q] as const,
  detail: (jobId: string) => [...syncKeys.all, "detail", jobId] as const,
  log: (jobId: string, tail: number) =>
    [...syncKeys.all, "log", jobId, tail] as const,
};

export function useSyncJobList(q: SyncJobListQuery) {
  return useQuery({
    queryKey: syncKeys.list(q),
    queryFn: () => listSyncJobs(q),
    placeholderData: keepPreviousData,
  });
}
