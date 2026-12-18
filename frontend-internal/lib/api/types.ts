import { z } from "zod";

export type Page<T> = {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
};

export const PageSchema = <T extends z.ZodTypeAny>(item: T) =>
  z.object({
    items: z.array(item),
    total: z.number(),
    page: z.number(),
    size: z.number(),
    pages: z.number(),
  });

// Auth
export const TokenResponse = z.object({
  access_token: z.string(),
  token_type: z.string(),
});

export const AdminOut = z.object({
  id: z.string().uuid(),
  email: z.string().email(),
  full_name: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Admin = z.infer<typeof AdminOut>;

export const UserMeOut = z.object({
  id: z.string().uuid(),
  // SIMPUS SSO users have no email; they're identified by their SIMPUS username.
  email: z.string().email().nullable(),
  username: z.string().nullish(),
  full_name: z.string(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});

// Puskesmas
// Default domicile for the ASIK "create new patient" flow — the 4 admin levels
// picked from ASIK's teritorial-service so they match the registration cascade.
export const AsikAlamatLevel = z.object({ name: z.string(), code: z.string() });
export type AsikAlamatLevel = z.infer<typeof AsikAlamatLevel>;

export const AsikDefaultAlamat = z.object({
  provinsi: AsikAlamatLevel,
  kota: AsikAlamatLevel,
  kecamatan: AsikAlamatLevel,
  kelurahan: AsikAlamatLevel,
});
export type AsikDefaultAlamat = z.infer<typeof AsikDefaultAlamat>;

export const PuskesmasOut = z.object({
  id: z.string().uuid(),
  name: z.string(),
  epus_url: z.string().nullable(),
  asik_default_alamat: AsikDefaultAlamat.nullable(),
  // SIMPUS id_puskesmas link. Optional so the list still parses against a
  // backend that predates it.
  simpus_puskesmas_id: z.number().int().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Puskesmas = z.infer<typeof PuskesmasOut>;

export const PuskesmasDetailOut = PuskesmasOut.extend({
  is_epus_cred_set: z.boolean(),
  is_asik_cred_set: z.boolean(),
  // ASIK credential audit + login breaker. Optional so the detail still parses
  // against a backend that predates them.
  asik_cred_updated_at: z.string().nullable().optional(),
  asik_cred_updated_by: z.string().nullable().optional(),
  asik_login_failures: z.number().int().nullable().optional(),
  asik_login_paused_at: z.string().nullable().optional(),
  asik_login_pause_reason: z.string().nullable().optional(),
});
export type PuskesmasDetail = z.infer<typeof PuskesmasDetailOut>;

// Admin-set link to SIMPUS `id_puskesmas`; null clears it.
const SimpusPuskesmasId = z
  .number({ error: "ID SIMPUS harus berupa angka" })
  .int("ID SIMPUS harus bilangan bulat")
  .positive("ID SIMPUS harus lebih dari 0")
  .max(2_147_483_647, "ID SIMPUS terlalu besar")
  .nullable()
  .optional();

export const PuskesmasCreate = z.object({
  name: z.string().min(1, "Name is required"),
  asik_default_alamat: AsikDefaultAlamat.nullable().optional(),
  simpus_puskesmas_id: SimpusPuskesmasId,
});
export type PuskesmasCreateInput = z.infer<typeof PuskesmasCreate>;

export const PuskesmasUpdate = z.object({
  name: z.string().min(1, "Name is required").optional(),
  asik_default_alamat: AsikDefaultAlamat.nullable().optional(),
  simpus_puskesmas_id: SimpusPuskesmasId,
});
export type PuskesmasUpdateInput = z.infer<typeof PuskesmasUpdate>;

export const CredIn = z.object({
  email: z.string().min(1),
  password: z.string().min(1),
});
export type CredInput = z.infer<typeof CredIn>;
export const CredOut = CredIn;

// ASIK credential status (staff `/me/puskesmas/asik-credential` and the admin
// resume endpoint). Write-only: the stored value is never returned.
// Last petugas "Cek kredensial" (login-only ASIK check, backend
// app/services/asik_cred_check.py). checked_at = start time while running.
export const AsikCredCheck = z.object({
  status: z.enum(["running", "ok", "wrong_credentials", "failed"]),
  message: z.string(),
  checked_at: z.string().nullable(),
  checked_by: z.string().nullable(),
});
export type AsikCredCheck = z.infer<typeof AsikCredCheck>;

export const AsikCredStatus = z.object({
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  has_credential: z.boolean(),
  updated_at: z.string().nullable(),
  updated_by: z.string().nullable(),
  login_failures: z.number().int(),
  paused_at: z.string().nullable(),
  pause_reason: z.string().nullable(),
  last_check: AsikCredCheck.nullable().optional(),
});
export type AsikCredStatus = z.infer<typeof AsikCredStatus>;

export const AsikCredIn = z.object({
  email: z.string().trim().min(1, "Wajib diisi"),
  password: z.string().min(1, "Wajib diisi"),
});
export type AsikCredInput = z.infer<typeof AsikCredIn>;

// User
export const UserOut = z.object({
  id: z.string().uuid(),
  // SIMPUS SSO users have no email (they're identified by SIMPUS username).
  email: z.string().email().nullable(),
  username: z.string().nullable().optional(),
  full_name: z.string(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type User = z.infer<typeof UserOut>;

export const UserCreate = z.object({
  email: z.string().email(),
  password: z.string().min(8).max(72),
  full_name: z.string().min(1),
  puskesmas_id: z.string().uuid(),
});
export type UserCreateInput = z.infer<typeof UserCreate>;

export const UserUpdate = z.object({
  email: z.string().email().optional(),
  password: z.string().min(8).max(72).optional().or(z.literal("")),
  full_name: z.string().min(1).optional(),
  puskesmas_id: z.string().uuid().optional(),
});
export type UserUpdateInput = z.infer<typeof UserUpdate>;

// LlmConfig
// Free-form: any value the chosen provider accepts (low/medium/high/xhigh,
// none/minimal, max, …). "" = use provider default (omit). Capped to match the
// backend column; Test connection is how you verify a value actually works.
export const ReasoningEffort = z.string().max(16);
export type ReasoningEffortT = z.infer<typeof ReasoningEffort>;

export const LlmConfigOut = z.object({
  id: z.string().uuid(),
  provider: z.string(),
  model: z.string(),
  base_url: z.string(),
  is_active: z.boolean(),
  is_active_captcha: z.boolean(),
  label: z.string().nullable(),
  reasoning_effort: z.string().nullable(),
  route_order: z.string().nullable(),
  input_price_per_1m: z.union([z.string(), z.number()]).nullable(),
  output_price_per_1m: z.union([z.string(), z.number()]).nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type LlmConfig = z.infer<typeof LlmConfigOut>;

const usdPrice = z
  .union([z.string(), z.number()])
  .nullish()
  .refine(
    (v) => v == null || v === "" || /^\d+(\.\d{1,2})?$/.test(String(v)),
    { message: "max 2 decimal places" },
  );

export const LlmConfigCreate = z.object({
  provider: z.string().min(1),
  model: z.string().min(1),
  base_url: z.string().url(),
  api_key: z.string().min(1),
  is_active: z.boolean(),
  is_active_captcha: z.boolean(),
  label: z.string().nullish(),
  reasoning_effort: ReasoningEffort.nullish(),
  route_order: z.string().nullish(),
  input_price_per_1m: usdPrice,
  output_price_per_1m: usdPrice,
});
export type LlmConfigCreateInput = z.infer<typeof LlmConfigCreate>;

export const LlmConfigUpdate = z.object({
  provider: z.string().min(1).optional(),
  model: z.string().min(1).optional(),
  base_url: z.string().url().optional(),
  api_key: z.string().min(1).optional().or(z.literal("")),
  label: z.string().nullish(),
  reasoning_effort: ReasoningEffort.nullish(),
  route_order: z.string().nullish(),
  input_price_per_1m: usdPrice,
  output_price_per_1m: usdPrice,
});
export type LlmConfigUpdateInput = z.infer<typeof LlmConfigUpdate>;

export const LlmConfigTestIn = z.object({
  provider: z.string().min(1),
  model: z.string().min(1),
  base_url: z.string().url(),
  reasoning_effort: ReasoningEffort.nullish(),
  route_order: z.string().nullish(),
  api_key: z.string().optional(),
  config_id: z.string().uuid().optional(),
});
export type LlmConfigTestInInput = z.infer<typeof LlmConfigTestIn>;

export const LlmConfigTestOut = z.object({
  ok: z.boolean(),
  model: z.string(),
  latency_ms: z.number().nullable().optional(),
  reply: z.string().nullable().optional(),
  error: z.string().nullable().optional(),
});
export type LlmConfigTestResult = z.infer<typeof LlmConfigTestOut>;

// LlmLog
export const LlmLogOut = z.object({
  id: z.string().uuid(),
  llm_config_id: z.string().uuid(),
  scrape_job_id: z.string().uuid().nullable(),
  merge_job_id: z.string().uuid().nullable().optional(),
  patient_id: z.string().uuid().nullable().optional(),
  puskesmas_id: z.string().uuid().nullable().optional(),
  source: z.string(),
  model: z.string(),
  input_tokens: z.number().nullable(),
  output_tokens: z.number().nullable(),
  reasoning_tokens: z.number().nullable(),
  total_tokens: z.number().nullable(),
  prompt_cost: z.union([z.string(), z.number()]).nullable(),
  completion_cost: z.union([z.string(), z.number()]).nullable(),
  total_cost: z.union([z.string(), z.number()]).nullable(),
  latency_ms: z.number().nullable(),
  success: z.boolean(),
  error: z.string().nullable(),
  created_at: z.string(),
  superseded_by_success: z.boolean().optional().default(false),
});
export type LlmLog = z.infer<typeof LlmLogOut>;

export const LlmUsageBucket = z.object({
  bucket: z.string(),
  calls: z.number(),
  input_tokens: z.number(),
  output_tokens: z.number(),
  prompt_cost: z.union([z.string(), z.number()]).nullable(),
  completion_cost: z.union([z.string(), z.number()]).nullable(),
  total_cost: z.union([z.string(), z.number()]).nullable(),
});
export type LlmUsageBucketT = z.infer<typeof LlmUsageBucket>;

// Scrape
export type ScrapeKind = "asik" | "epus" | "asik_sekolah";
export type ScrapeStatus =
  | "pending"
  | "running"
  | "success"
  | "failed"
  | "cancelled";

export const ScrapeJobOut = z.object({
  id: z.string().uuid(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  patient_id: z.string().uuid().nullable(),
  patient_nik: z.string().nullable(),
  patient_name: z.string().nullable(),
  kind: z.enum(["asik", "epus", "asik_sekolah"]),
  date_filter: z.string().nullable(),
  status: z.enum(["pending", "running", "success", "failed", "cancelled"]),
  triggered_by_id: z.string().uuid(),
  triggered_by_type: z.enum(["admin", "user", "cron"]),
  celery_task_id: z.string().nullable(),
  scraped_count: z.number().nullable(),
  inserted_count: z.number().nullable(),
  updated_count: z.number().nullable(),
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
  cron_run_id: z.string().uuid().nullable(),
  parent_gdp_job_id: z.string().uuid().nullable(),
  target_nik: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type ScrapeJob = z.infer<typeof ScrapeJobOut>;

export const ScrapeStart = z.object({
  date: z.string().nullish(),
});
export type ScrapeStartInput = z.infer<typeof ScrapeStart>;

export const ScrapeJobLogOut = z.object({
  lines: z.array(z.string()),
});

// Patient types live in the shared feature module now: @/features/patients/types

// Merge
export type MergeStatus =
  | "pending"
  | "running"
  | "success"
  | "failed"
  | "cancelled";

export const MergeJobOut = z.object({
  id: z.string().uuid(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  patient_id: z.string().uuid().nullable(),
  patient_nik: z.string().nullable(),
  patient_name: z.string().nullable(),
  date_filter: z.string().nullable(),
  status: z.enum(["pending", "running", "success", "failed", "cancelled"]),
  triggered_by_id: z.string().uuid(),
  triggered_by_type: z.enum(["admin", "user", "cron"]),
  celery_task_id: z.string().nullable(),
  force_remerge: z.boolean(),
  total_count: z.number().nullable(),
  processed_count: z.number().nullable(),
  succeeded_count: z.number().nullable(),
  failed_count: z.number().nullable(),
  skipped_count: z.number().nullable(),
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
  cron_run_id: z.string().uuid().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type MergeJob = z.infer<typeof MergeJobOut>;

export const MergeStart = z.object({
  date: z.string().nullish(),
  date_from: z.string().nullish(),
  date_to: z.string().nullish(),
  force: z.boolean(),
});
export type MergeStartInput = z.infer<typeof MergeStart>;

export const MergePreviewOut = z.object({
  matched_count: z.number(),
  pending_count: z.number(),
  already_merged_count: z.number(),
});
export type MergePreview = z.infer<typeof MergePreviewOut>;

export const MergeJobLogOut = z.object({
  lines: z.array(z.string()),
});

// Sync (ASIK form-fill)
export const SyncJobLogOut = z.object({
  lines: z.array(z.string()),
});

// Capacity stats
const JobCapacityStatsOut = z.object({
  sample_size: z.number(),
  total_patients: z.number(),
  total_duration_sec: z.number(),
  avg_duration_per_patient_sec: z.number().nullable(),
  cpu_avg_pct: z.number().nullable(),
  cpu_peak_pct: z.number().nullable(),
  mem_avg_mb: z.number().nullable(),
  mem_peak_mb: z.number().nullable(),
  total_llm_cost_usd: z.number().nullable(),
  avg_llm_cost_per_patient_usd: z.number().nullable(),
});

export const CapacityStatsOut = z.object({
  window_days: z.number(),
  scrape: JobCapacityStatsOut,
  merge: JobCapacityStatsOut,
});
export type CapacityStats = z.infer<typeof CapacityStatsOut>;
export type JobCapacityStats = z.infer<typeof JobCapacityStatsOut>;

// Cron
export type CronRunStatus =
  | "pending"
  | "running"
  | "success"
  | "failed"
  | "cancelled";
export type CronStep = "asik" | "epus" | "simpus" | "merge" | "sync" | "create";

export const CronMergeMode = z.enum(["normal", "force_remerge", "no_merge"]);
export type CronMergeModeT = z.infer<typeof CronMergeMode>;

// Optional ASIK sync step after merge: off (default) | normal (only-not-synced) |
// force_resync (re-sync all). Mirrors CronMergeMode.
export const CronSyncMode = z.enum(["off", "normal", "force_resync"]);
export type CronSyncModeT = z.infer<typeof CronSyncMode>;

// "none" = sync-only backfill: no rescrape, run merge (matched-but-unmerged)
// then the ASIK sync step over existing data. Requires sync on + not no_merge.
export const CronSourceScope = z.enum(["both", "epus_only", "asik_only", "none"]);
export type CronSourceScopeT = z.infer<typeof CronSourceScope>;

export const CronConfigOut = z.object({
  id: z.string().uuid(),
  puskesmas_id: z.string().uuid(),
  hour: z.number().int().min(0).max(23),
  minute: z.number().int().min(0).max(59),
  target_offset_days: z.number().int().min(-1).max(0),
  lookback_days: z.number().int().min(1).max(14),
  enabled: z.boolean(),
  merge_mode: CronMergeMode,
  sync_mode: CronSyncMode,
  create_new: z.boolean(),
  next_run_at: z.string(),
  last_fired_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type CronConfig = z.infer<typeof CronConfigOut>;

export const CronConfigCreate = z
  .object({
    hour: z.number().int().min(0).max(23),
    minute: z.number().int().min(0).max(59),
    target_offset_days: z.number().int().min(-1).max(0),
    lookback_days: z.number().int().min(1).max(14),
    enabled: z.boolean(),
    merge_mode: CronMergeMode,
    sync_mode: CronSyncMode,
    create_new: z.boolean(),
  })
  // create_new runs AFTER the sync step, so it requires sync on — mirror backend.
  .refine((v) => !v.create_new || v.sync_mode !== "off", {
    message: "Create-in-ASIK requires ASIK sync to be on",
    path: ["create_new"],
  });
export type CronConfigCreateInput = z.infer<typeof CronConfigCreate>;

export const CronConfigUpdate = z.object({
  hour: z.number().int().min(0).max(23).optional(),
  minute: z.number().int().min(0).max(59).optional(),
  target_offset_days: z.number().int().min(-1).max(0).optional(),
  lookback_days: z.number().int().min(1).max(14).optional(),
  enabled: z.boolean().optional(),
  merge_mode: CronMergeMode.optional(),
  sync_mode: CronSyncMode.optional(),
  create_new: z.boolean().optional(),
});
export type CronConfigUpdateInput = z.infer<typeof CronConfigUpdate>;

export const CronRunOut = z.object({
  id: z.string().uuid(),
  cron_config_id: z.string().uuid().nullable(),
  cron_backfill_id: z.string().uuid().nullable(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  target_date: z.string(),
  source_scope: CronSourceScope,
  status: z.enum(["pending", "running", "success", "failed", "cancelled"]),
  current_step: z.enum(["asik", "epus", "simpus", "merge", "sync", "create"]).nullable(),
  current_step_attempt: z.number(),
  failed_step: z.enum(["asik", "epus", "simpus", "merge", "sync", "create"]).nullable(),
  asik_scrape_job_id: z.string().uuid().nullable(),
  epus_scrape_job_id: z.string().uuid().nullable(),
  merge_job_id: z.string().uuid().nullable(),
  triggered_by_id: z.string().uuid().nullable(),
  error_message: z.string().nullable(),
  started_at: z.string().nullable(),
  finished_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type CronRun = z.infer<typeof CronRunOut>;

// Per-patient ASIK-sync progress for one cron run. `total` is the denominator
// stamped when the sync step started; null for runs that never reached SYNC.
export const CronRunSyncSummaryOut = z.object({
  total: z.number().nullable(),
  pending: z.number(),
  running: z.number(),
  success: z.number(),
  failed: z.number(),
  cancelled: z.number(),
});
export type CronRunSyncSummary = z.infer<typeof CronRunSyncSummaryOut>;

export type CronBackfillStatus =
  | "pending"
  | "running"
  | "success"
  | "failed"
  | "cancelled";

export const CronBackfillCreate = z
  .object({
    puskesmas_id: z.string().uuid(),
    date_from: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    date_to: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    merge_mode: CronMergeMode,
    source_scope: CronSourceScope,
    mandiri_only: z.boolean().optional(),
    sync_mode: CronSyncMode.optional(),
    create_new: z.boolean().optional(),
  })
  .refine((v) => v.date_from <= v.date_to, {
    message: "date_from must be <= date_to",
    path: ["date_to"],
  })
  // create_new runs after sync, so it requires sync on — mirror backend.
  .refine((v) => !v.create_new || (v.sync_mode ?? "off") !== "off", {
    message: "Create-in-ASIK requires ASIK sync to be on",
    path: ["create_new"],
  })
  // Source "none" is sync-only over existing data: it can't scrape (mandiri),
  // can't skip merge, and needs sync on — mirror the backend validator.
  .refine((v) => v.source_scope !== "none" || !v.mandiri_only, {
    message: "Source “None” cannot be combined with Pemeriksaan Mandiri",
    path: ["source_scope"],
  })
  .refine((v) => v.source_scope !== "none" || (v.sync_mode ?? "off") !== "off", {
    message: "Source “None” requires ASIK sync to be on",
    path: ["sync_mode"],
  })
  .refine((v) => v.source_scope !== "none" || v.merge_mode !== "no_merge", {
    message: "Source “None” cannot use No merge",
    path: ["merge_mode"],
  });
export type CronBackfillCreateInput = z.infer<typeof CronBackfillCreate>;

export const CronBackfillOut = z.object({
  id: z.string().uuid(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  date_from: z.string(),
  date_to: z.string(),
  cursor_date: z.string().nullable(),
  status: z.enum(["pending", "running", "success", "failed", "cancelled"]),
  merge_mode: CronMergeMode,
  source_scope: CronSourceScope,
  mandiri_only: z.boolean(),
  sync_mode: CronSyncMode,
  create_new: z.boolean(),
  triggered_by_id: z.string().uuid().nullable(),
  current_cron_run_id: z.string().uuid().nullable(),
  total_dates: z.number().int(),
  completed_dates: z.number().int(),
  failed_date: z.string().nullable(),
  error_message: z.string().nullable(),
  started_at: z.string().nullable(),
  finished_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type CronBackfill = z.infer<typeof CronBackfillOut>;
