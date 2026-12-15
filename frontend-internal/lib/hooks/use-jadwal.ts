import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getMyJadwal, setMyJadwal, type JadwalInput } from "@/lib/api/jadwal";

export const jadwalKeys = {
  all: ["jadwal"] as const,
  mine: () => [...jadwalKeys.all, "me"] as const,
};

export function useMyJadwal() {
  return useQuery({
    queryKey: jadwalKeys.mine(),
    queryFn: getMyJadwal,
  });
}

export function useSetMyJadwal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: JadwalInput) => setMyJadwal(input),
    onSuccess: (jadwal) => qc.setQueryData(jadwalKeys.mine(), jadwal),
  });
}
