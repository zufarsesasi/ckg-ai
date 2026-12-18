import { z } from "zod";

// Re-declared here (not imported from @/lib/api/types) so the patients feature
// is self-contained.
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

export const MatchStatus = z.enum(["asik_only", "epus_only", "matched"]);
export type MatchStatus = z.infer<typeof MatchStatus>;

// A field whose SIMPUS value broke the merge's numeric bounds
// (backend app/services/plausibility.py). Labels + bounds only, no values.
export const ImplausibleField = z.object({
  field: z.string(),
  lo: z.number(),
  hi: z.number(),
});
export type ImplausibleField = z.infer<typeof ImplausibleField>;

export const PatientOut = z.object({
  id: z.string().uuid(),
  puskesmas_id: z.string().uuid(),
  nik: z.string(),
  nama: z.string(),
  match_status: MatchStatus,
  has_asik_data: z.boolean(),
  has_epus_data: z.boolean(),
  // A paired SIMPUS visit (same NIK + date) — the single-entry source.
  has_simpus_data: z.boolean(),
  has_merged_data: z.boolean(),
  merged_at: z.string().nullable(),
  // Last successful sync / create into ASIK (null = not sent yet).
  asik_synced_at: z.string().nullable().optional(),
  filter_date: z.string(),
  ruangan: z.string(),
  birth_date: z.string().nullable(),
  // epus_only + this true = a "create in ASIK" candidate.
  epus_tandai_ckg: z.boolean().nullable().optional(),
  implausible_fields: z.array(ImplausibleField).nullable().optional(),
  // List endpoint only.
  puskesmas_name: z.string().nullable().optional(),
  // "Hanya SIMPUS" only: why it is not / not yet registered in ASIK — a code +
  // one plain sentence (backend app/services/create_skip_reason.py).
  asik_status: z.string().nullable().optional(),
  asik_status_alasan: z.string().nullable().optional(),
  // "Hanya SIMPUS" only: registering needs the guardian (wali) flow.
  asik_perlu_wali: z.boolean().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Patient = z.infer<typeof PatientOut>;

export const PatientDecryptedOut = z.object({
  id: z.string().uuid(),
  puskesmas_id: z.string().uuid(),
  nik: z.string(),
  nama: z.string(),
  match_status: MatchStatus,
  scraped_asik_data: z.unknown().nullable(),
  scraped_epus_data: z.unknown().nullable(),
  merged_data: z.unknown().nullable(),
  merged_at: z.string().nullable(),
  filter_date: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type PatientDecrypted = z.infer<typeof PatientDecryptedOut>;

export const AsikPreviewOut = z.object({
  id: z.string().uuid(),
  forms: z.record(z.string(), z.record(z.string(), z.unknown())),
  // Values outside their field's numeric bounds: blanked in `forms` by the
  // backend (never sent to ASIK) and listed here with the original value.
  out_of_range: z
    .array(
      z.object({
        form: z.string(),
        field: z.string(),
        value: z.unknown(),
        lo: z.number(),
        hi: z.number(),
      }),
    )
    .default([]),
});
export type AsikPreview = z.infer<typeof AsikPreviewOut>;
