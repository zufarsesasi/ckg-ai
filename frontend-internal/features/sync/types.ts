import { z } from "zod";

export const SyncStatus = z.enum([
  "pending",
  "running",
  "success",
  "failed",
  "cancelled",
]);
export type SyncStatus = z.infer<typeof SyncStatus>;

export const SyncJobOut = z.object({
  id: z.string().uuid(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  patient_id: z.string().uuid(),
  patient_name: z.string(),
  patient_nik: z.string(),
  status: SyncStatus,
  triggered_by_id: z.string().uuid(),
  triggered_by_type: z.enum(["admin", "user", "cron"]),
  celery_task_id: z.string().nullable(),
  forms_total: z.number().nullable(),
  forms_succeeded: z.number().nullable(),
  forms_failed: z.number().nullable(),
  forms_skipped: z.number().nullable(),
  duration_seconds: z.number().nullable(),
  cpu_avg_pct: z.number().nullable(),
  cpu_peak_pct: z.number().nullable(),
  mem_avg_mb: z.number().nullable(),
  mem_peak_mb: z.number().nullable(),
  resource_samples: z.number().nullable(),
  notes: z.string().nullable(),
  started_at: z.string().nullable(),
  finished_at: z.string().nullable(),
  error_message: z.string().nullable(),
  // Plain-language reason for staff, computed by the backend.
  failure_reason: z.string().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type SyncJob = z.infer<typeof SyncJobOut>;

// GET /sync/jobs/{id} only. Optional so a SyncJob from a mutation can sit in
// the same detail cache entry. The patient keeps only its latest sync's
// defaults, so they are null for an older job.
export const SyncJobDetailOut = SyncJobOut.extend({
  asik_default_fills: z
    .array(
      z.object({
        layanan: z.string().nullable(),
        question: z.string().nullable(),
        value: z.unknown(),
        kind: z.string().nullable(),
      }),
    )
    .nullable()
    .optional(),
  asik_default_fills_is_latest: z.boolean().optional(),
});
export type SyncJobDetail = z.infer<typeof SyncJobDetailOut>;
