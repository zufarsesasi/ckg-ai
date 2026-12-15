import { http } from "./client";
import { AsikCredStatus, type AsikCredInput } from "./types";

export async function getMyAsikCredential(): Promise<AsikCredStatus> {
  const { data } = await http.get("/me/puskesmas/asik-credential");
  return AsikCredStatus.parse(data);
}

export async function setMyAsikCredential(input: AsikCredInput): Promise<AsikCredStatus> {
  const { data } = await http.put("/me/puskesmas/asik-credential", input);
  return AsikCredStatus.parse(data);
}

export async function clearMyAsikCredential(): Promise<AsikCredStatus> {
  const { data } = await http.delete("/me/puskesmas/asik-credential");
  return AsikCredStatus.parse(data);
}
