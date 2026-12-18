// Daftar rekaman layar. Tambahkan klip baru di sini setelah `npm run record:epN`:
//   import ep1Kredensial from "../../public/rekaman/ep1-kredensial.json";
//   const raw: Record<string, unknown> = { "ep1-kredensial": ep1Kredensial };
export type ClipEvent = {
  t: number; type: "move" | "click" | "type" | "typed" | "focus" | "mark" | "region";
  x: number; y: number; w: number; h: number; label?: string; name?: string; text?: string;
};
export type Clip = { name: string; viewport: { width: number; height: number }; mobile: boolean; durationMs: number; events: ClipEvent[] };

import ep1Simpus from "../../public/rekaman/ep1-simpus.json";
import ep1Ckgbot from "../../public/rekaman/ep1-ckgbot.json";
import ep2Simpus from "../../public/rekaman/ep2-simpus.json";
import ep2SimpusCepat from "../../public/rekaman/ep2-simpus-cepat.json";
import ep2Rina from "../../public/rekaman/ep2-rina.json";
import ep2Ckgbot from "../../public/rekaman/ep2-ckgbot.json";
import ep3Masuk from "../../public/rekaman/ep3-masuk.json";
import ep3Pagi from "../../public/rekaman/ep3-pagi.json";
import ep3Simpus from "../../public/rekaman/ep3-simpus.json";
import ep3Sesudah from "../../public/rekaman/ep3-sesudah.json";
import ep4Pemantau from "../../public/rekaman/ep4-pemantau.json";
import ep5Admin from "../../public/rekaman/ep5-admin.json";
import ep5Lanjutkan from "../../public/rekaman/ep5-lanjutkan.json";
import ep6Masuk from "../../public/rekaman/ep6-masuk.json";
import ep6Jadwal from "../../public/rekaman/ep6-jadwal.json";
import ep6Gabung from "../../public/rekaman/ep6-gabung.json";
import ep6Dashboard from "../../public/rekaman/ep6-dashboard.json";
import faqPetugas from "../../public/rekaman/faq-petugas.json";

const raw: Record<string, unknown> = {
  "ep1-simpus": ep1Simpus, "ep1-ckgbot": ep1Ckgbot,
  "ep2-simpus": ep2Simpus, "ep2-simpus-cepat": ep2SimpusCepat, "ep2-rina": ep2Rina, "ep2-ckgbot": ep2Ckgbot,
  "ep3-masuk": ep3Masuk, "ep3-pagi": ep3Pagi, "ep3-simpus": ep3Simpus, "ep3-sesudah": ep3Sesudah,
  "ep4-pemantau": ep4Pemantau,
  "ep5-admin": ep5Admin, "ep5-lanjutkan": ep5Lanjutkan,
  "ep6-masuk": ep6Masuk, "ep6-jadwal": ep6Jadwal, "ep6-gabung": ep6Gabung, "ep6-dashboard": ep6Dashboard,
  "faq-petugas": faqPetugas,
};
export type ClipName = string;
export const clip = (name: ClipName): Clip => {
  if (!raw[name]) throw new Error(`klip ${name} belum didaftarkan di src/lib/clips.ts`);
  return { name, ...(raw[name] as Omit<Clip, "name">) };
};

/** Penunjuk waktu di dalam klip. */
export type Sel = "start" | "end" | { mark: string; shift?: number } | { ev: ClipEvent["type"]; label: string; nth?: number; shift?: number };

export const findEvent = (c: Clip, sel: Exclude<Sel, "start" | "end">): ClipEvent => {
  const list = "mark" in sel
    ? c.events.filter((e) => e.type === "mark" && e.name === sel.mark)
    : c.events.filter((e) => e.type === sel.ev && e.label === sel.label);
  const e = list["nth" in sel ? (sel.nth ?? 0) : 0];
  if (!e) throw new Error(`${c.name}: event ${JSON.stringify(sel)} tidak ada`);
  return e;
};
export const timeOf = (c: Clip, sel: Sel): number => {
  if (sel === "start") return 0;
  if (sel === "end") return c.durationMs;
  return findEvent(c, sel).t + ("shift" in sel ? (sel.shift ?? 0) : 0);
};
