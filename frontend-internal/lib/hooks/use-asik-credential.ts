import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  clearMyAsikCredential,
  getMyAsikCredential,
  setMyAsikCredential,
} from "@/lib/api/asik-credential";
import type { Jadwal } from "@/lib/api/jadwal";
import type { AsikCredInput, AsikCredStatus } from "@/lib/api/types";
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
