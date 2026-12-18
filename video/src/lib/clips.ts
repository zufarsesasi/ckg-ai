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

const raw: Record<string, unknown> = {
  "ep1-simpus": ep1Simpus, "ep1-ckgbot": ep1Ckgbot,
  "ep2-simpus": ep2Simpus, "ep2-simpus-cepat": ep2SimpusCepat, "ep2-rina": ep2Rina, "ep2-ckgbot": ep2Ckgbot,
  "ep3-masuk": ep3Masuk, "ep3-pagi": ep3Pagi, "ep3-simpus": ep3Simpus, "ep3-sesudah": ep3Sesudah,
  "ep4-pemantau": ep4Pemantau,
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
