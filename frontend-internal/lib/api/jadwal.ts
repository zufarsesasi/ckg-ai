import { z } from "zod";
import { http } from "./client";

// Petugas' own daily schedule (`/me/puskesmas/jadwal`). Plain fields only; the
// admin-only knobs (merge mode, lookback, backfills) never reach this surface.
export const JadwalOut = z.object({
  ada: z.boolean(),
  aktif: z.boolean(),
  jam: z.number().int(),
  menit: z.number().int(),
  isi_asik: z.boolean(),
  daftarkan_pasien_baru: z.boolean(),
  next_run_at: z.string().nullable(),
  last_fired_at: z.string().nullable(),
  kredensial_asik_terisi: z.boolean(),
  login_asik_dijeda: z.boolean(),
  alamat_default_terisi: z.boolean(),
  // Outcome of the latest scheduled run; alasan is a plain sentence, never the
  // raw error. null = no scheduled run yet.
  proses_terakhir: z
    .object({
      status: z.enum(["berjalan", "berhasil", "gagal", "dibatalkan"]),
      mulai: z.string().nullable(),
      selesai: z.string().nullable(),
      tanggal_gagal: z.string().nullable(),
      langkah_gagal: z.string().nullable(),
      alasan: z.string().nullable(),
    })
    .nullable()
    .optional(),
});
export type Jadwal = z.infer<typeof JadwalOut>;
export type ProsesTerakhir = NonNullable<Jadwal["proses_terakhir"]>;

export const JadwalIn = z
  .object({
    aktif: z.boolean(),
    jam: z.number().int().min(0).max(23),
    menit: z.number().int().min(0).max(59),
    isi_asik: z.boolean(),
    daftarkan_pasien_baru: z.boolean(),
  })
  .refine((v) => v.isi_asik || !v.daftarkan_pasien_baru, {
    path: ["daftarkan_pasien_baru"],
    message: "Hanya bisa aktif bila pengisian formulir ASIK aktif",
  });
export type JadwalInput = z.infer<typeof JadwalIn>;

export async function getMyJadwal(): Promise<Jadwal> {
  const { data } = await http.get("/me/puskesmas/jadwal");
  return JadwalOut.parse(data);
}

export async function setMyJadwal(input: JadwalInput): Promise<Jadwal> {
  const { data } = await http.put("/me/puskesmas/jadwal", input);
  return JadwalOut.parse(data);
}
