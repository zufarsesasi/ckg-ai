import { http } from "@/lib/api/client";
import { PageSchema, type Page } from "@shared/patients/types";
import { SyncJobOut, type SyncJob, type SyncStatus } from "./types";

// Read-only surface only. Starting / cancelling a sync is internal-only and
// stays in frontend-internal so the client bundle ships no way to trigger it.
export type SyncJobListQuery = {
  page: number;
  size: number;
  puskesmas_id?: string;
  patient_id?: string;
  status?: SyncStatus;
};

export async function listSyncJobs(q: SyncJobListQuery): Promise<Page<SyncJob>> {
  const { data } = await http.get(`/sync/jobs`, { params: q });
  return PageSchema(SyncJobOut).parse(data);
}
