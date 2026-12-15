"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  clearMyAsikCredential,
  getMyAsikCredential,
  setMyAsikCredential,
} from "@/lib/api/asik-credential";
import type { AsikCredInput } from "@/lib/api/types";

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

export function useSetMyAsikCredential() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: AsikCredInput) => setMyAsikCredential(input),
    onSuccess: (status) => qc.setQueryData(asikCredentialKeys.mine(), status),
  });
}

export function useClearMyAsikCredential() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: clearMyAsikCredential,
    onSuccess: (status) => qc.setQueryData(asikCredentialKeys.mine(), status),
  });
}
