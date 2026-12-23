import { format } from "date-fns";
import { create } from "zustand";

function today(): string {
  // Local date — patient.filter_date is the local scrape date, so UTC slice would mismatch around midnight WIB.
  return format(new Date(), "yyyy-MM-dd");
}

type MergedFilter = "all" | "merged" | "unmerged";

type State = {
  page: number;
  q: string;
  puskesmasId: string;
  // Visit-date range (inclusive), "" = open end. Both default to today.
  dateFrom: string;
  dateTo: string;
  matchStatus: string;
  merged: MergedFilter;
  // umur/age range — kept as strings (raw input); empty = unset. Each setter
  // resets page to 1 (per the list-filter convention).
  minAge: string;
  maxAge: string;
  // Only patients whose merge flagged a value outside the numeric bounds.
  implausibleOnly: boolean;
  setPage: (p: number) => void;
  setQ: (q: string) => void;
  setPuskesmasId: (id: string) => void;
  // Each keeps from <= to by moving the other end along.
  setDateFrom: (d: string) => void;
  setDateTo: (d: string) => void;
  clearDates: () => void;
  setMatchStatus: (s: string) => void;
  setMerged: (m: MergedFilter) => void;
  setMinAge: (a: string) => void;
  setMaxAge: (a: string) => void;
  // Turning it on also clears the date range: the notification counts every date.
  setImplausibleOnly: (on: boolean) => void;
  reset: () => void;
};

const initial = {
  page: 1,
  q: "",
  puskesmasId: "",
  dateFrom: today(),
  dateTo: today(),
  matchStatus: "",
  merged: "all" as MergedFilter,
  minAge: "",
  maxAge: "",
  implausibleOnly: false,
};

export const usePatientsListStore = create<State>((set) => ({
  ...initial,
  setPage: (page) => set({ page }),
  setQ: (q) => set({ q, page: 1 }),
  setPuskesmasId: (puskesmasId) => set({ puskesmasId, page: 1 }),
  setDateFrom: (dateFrom) =>
    set((s) => ({
      dateFrom,
      dateTo: dateFrom && s.dateTo && s.dateTo < dateFrom ? dateFrom : s.dateTo,
      page: 1,
    })),
  setDateTo: (dateTo) =>
    set((s) => ({
      dateTo,
      dateFrom: dateTo && s.dateFrom && s.dateFrom > dateTo ? dateTo : s.dateFrom,
      page: 1,
    })),
  clearDates: () => set({ dateFrom: "", dateTo: "", page: 1 }),
  setMatchStatus: (matchStatus) => set({ matchStatus, page: 1 }),
  setMerged: (merged) => set({ merged, page: 1 }),
  setMinAge: (minAge) => set({ minAge, page: 1 }),
  setMaxAge: (maxAge) => set({ maxAge, page: 1 }),
  setImplausibleOnly: (implausibleOnly) =>
    set(
      implausibleOnly
        ? { implausibleOnly, dateFrom: "", dateTo: "", page: 1 }
        : { implausibleOnly, page: 1 },
    ),
  reset: () => set({ ...initial, dateFrom: today(), dateTo: today() }),
}));
