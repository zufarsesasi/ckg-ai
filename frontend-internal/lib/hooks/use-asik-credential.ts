import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  clearMyAsikCredential,
  getMyAsikCredential,
  setMyAsikCredential,
  startMyAsikCredentialCheck,
} from "@/lib/api/asik-credential";
import type { Jadwal } from "@/lib/api/jadwal";
import { AsikCredCheck, type AsikCredInput, type AsikCredStatus } from "@/lib/api/types";
import { readAuth } from "@/lib/auth/storage";
import { API_URL } from "@/lib/env";
import { jadwalKeys } from "@/lib/hooks/use-jadwal";

export const asikCredentialKeys = {
  all: ["asik-credential"] as const,
  mine: () => [...asikCredentialKeys.all, "me"] as const,
};

export function useMyAsikCredential() {
  return useQuery({
    queryKey: asikCredentialKeys.mine(),
    queryFn: getMyAsikCredential,
  });
}

// The jadwal response mirrors the credential and the login breaker (its
// "Kredensial ASIK belum diisi" / "dijeda" banners); every set/clear also
// lifts the breaker server-side, so patch both caches from the one status.
function applyCredStatus(qc: ReturnType<typeof useQueryClient>, status: AsikCredStatus) {
  qc.setQueryData(asikCredentialKeys.mine(), status);
  qc.setQueryData<Jadwal>(jadwalKeys.mine(), (old) =>
    old
      ? { ...old, kredensial_asik_terisi: status.has_credential, login_asik_dijeda: !!status.paused_at }
      : old,
  );
}

export function useSetMyAsikCredential() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: AsikCredInput) => setMyAsikCredential(input),
    onSuccess: (status) => applyCredStatus(qc, status),
  });
}

export function useClearMyAsikCredential() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: clearMyAsikCredential,
    onSuccess: (status) => applyCredStatus(qc, status),
  });
}

export function useStartMyAsikCredentialCheck() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: startMyAsikCredentialCheck,
    onSuccess: (status) => applyCredStatus(qc, status),
  });
}

// Live verdict of a running credential check over SSE. Patches last_check
// into the status cache; closes on the verdict (or when nothing runs) and on
// unmount. An "ok" verdict also reset login_failures server-side, so that one
// terminal event refetches the status once (§7.1 / §7.8 exception).
export function useAsikCredentialCheckStream(enabled: boolean) {
  const qc = useQueryClient();
  useEffect(() => {
    if (!enabled) return;
    const auth = readAuth();
    if (!auth) return;
    const url = new URL(`${API_URL}/me/puskesmas/asik-credential/check/stream`);
    url.searchParams.set("token", auth.token);
    const es = new EventSource(url.toString());
    es.addEventListener("state", (e) => {
      const parsed = AsikCredCheck.nullable().safeParse(JSON.parse((e as MessageEvent).data));
      const state = parsed.success ? parsed.data : null;
      qc.setQueryData<AsikCredStatus>(asikCredentialKeys.mine(), (old) =>
        old ? { ...old, last_check: state } : old,
      );
      if (state === null || state.status !== "running") {
        es.close();
        if (state?.status === "ok") {
          qc.invalidateQueries({ queryKey: asikCredentialKeys.mine() });
        }
      }
    });
    return () => es.close();
  }, [enabled, qc]);
}
