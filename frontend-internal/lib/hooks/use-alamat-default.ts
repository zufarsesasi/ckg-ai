import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getMyAlamatDefault, setMyAlamatDefault } from "@/lib/api/alamat-default";
import type { Jadwal } from "@/lib/api/jadwal";
import type { AsikDefaultAlamat } from "@/lib/api/types";
import { jadwalKeys } from "@/lib/hooks/use-jadwal";

export const alamatDefaultKeys = {
  all: ["alamat-default"] as const,
  mine: () => [...alamatDefaultKeys.all, "me"] as const,
};

export function useMyAlamatDefault() {
  return useQuery({
    queryKey: alamatDefaultKeys.mine(),
    queryFn: getMyAlamatDefault,
  });
}

export function useSetMyAlamatDefault() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: AsikDefaultAlamat) => setMyAlamatDefault(input),
    onSuccess: (saved) => {
      qc.setQueryData(alamatDefaultKeys.mine(), saved);
      // The jadwal response mirrors whether an address is set (drives the
      // "pasien baru dilewati" banner).
      qc.setQueryData<Jadwal>(jadwalKeys.mine(), (old) =>
        old ? { ...old, alamat_default_terisi: saved.alamat !== null } : old,
      );
    },
  });
}
