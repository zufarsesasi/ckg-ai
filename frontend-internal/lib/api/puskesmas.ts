import { http } from "./client";
import {
  PageSchema,
  PuskesmasOut,
  PuskesmasDetailOut,
  CredOut,
  AsikCredStatus,
  type Puskesmas,
  type PuskesmasDetail,
  type PuskesmasCreateInput,
  type PuskesmasUpdateInput,
  type CredInput,
  type Page,
} from "./types";

export type PuskesmasListQuery = { page: number; size: number; name?: string };

export async function listPuskesmas(q: PuskesmasListQuery): Promise<Page<Puskesmas>> {
  const { data } = await http.get("/puskesmas", { params: q });
  return PageSchema(PuskesmasOut).parse(data);
}

export async function getPuskesmas(id: string): Promise<PuskesmasDetail> {
  const { data } = await http.get(`/puskesmas/${id}`);
  return PuskesmasDetailOut.parse(data);
}

export async function createPuskesmas(input: PuskesmasCreateInput): Promise<Puskesmas> {
  const { data } = await http.post("/puskesmas", input);
  return PuskesmasOut.parse(data);
}

export async function updatePuskesmas(
  id: string,
  input: PuskesmasUpdateInput,
): Promise<PuskesmasDetail> {
  const payload: Record<string, unknown> = {};
  if (input.name !== undefined) payload.name = input.name;
  if (input.asik_default_alamat !== undefined)
    payload.asik_default_alamat = input.asik_default_alamat;
  if (input.simpus_puskesmas_id !== undefined)
    payload.simpus_puskesmas_id = input.simpus_puskesmas_id;
  const { data } = await http.patch(`/puskesmas/${id}`, payload);
  return PuskesmasDetailOut.parse(data);
}

export async function deletePuskesmas(id: string): Promise<void> {
  await http.delete(`/puskesmas/${id}`);
}

export type CredKind = "epus" | "asik";

export async function setCredentials(
  id: string,
  kind: CredKind,
  input: CredInput,
): Promise<void> {
  await http.put(`/puskesmas/${id}/credentials/${kind}`, input);
}

export async function clearCredentials(id: string, kind: CredKind): Promise<void> {
  await http.delete(`/puskesmas/${id}/credentials/${kind}`);
}

export async function decryptCredentials(id: string, kind: CredKind) {
  const { data } = await http.post(`/puskesmas/${id}/credentials/${kind}/decrypt`);
  return CredOut.parse(data);
}

/** Clear the ASIK login pause + failure counter without re-entering creds. */
export async function resumeAsikLogin(id: string): Promise<AsikCredStatus> {
  const { data } = await http.post(`/puskesmas/${id}/asik-login/resume`);
  return AsikCredStatus.parse(data);
}
