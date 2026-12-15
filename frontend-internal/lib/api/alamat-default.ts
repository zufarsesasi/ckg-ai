import { z } from "zod";
import { http } from "./client";
import { AsikAlamatLevel, AsikDefaultAlamat } from "./types";

// Petugas' own puskesmas default address for ASIK new-patient registration
// (`/me/puskesmas/alamat-default`). `saran` is the backend's live suggestion
// from the SIMPUS wilayah — only present while `alamat` is null; any level may
// be null (the resolver stops at the first level it cannot match).
export const AlamatDefaultOut = z.object({
  alamat: AsikDefaultAlamat.nullable(),
  saran: z
    .object({
      provinsi: AsikAlamatLevel.nullable(),
      kota: AsikAlamatLevel.nullable(),
      kecamatan: AsikAlamatLevel.nullable(),
      kelurahan: AsikAlamatLevel.nullable(),
    })
    .nullable(),
  diubah_oleh: z.string().nullable(),
  diubah_pada: z.string().nullable(),
});
export type AlamatDefault = z.infer<typeof AlamatDefaultOut>;

export async function getMyAlamatDefault(): Promise<AlamatDefault> {
  const { data } = await http.get("/me/puskesmas/alamat-default");
  return AlamatDefaultOut.parse(data);
}

export async function setMyAlamatDefault(
  input: AsikDefaultAlamat,
): Promise<AlamatDefault> {
  const { data } = await http.put("/me/puskesmas/alamat-default", input);
  return AlamatDefaultOut.parse(data);
}
