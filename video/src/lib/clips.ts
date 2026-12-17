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

const raw: Record<string, unknown> = { "ep1-simpus": ep1Simpus, "ep1-ckgbot": ep1Ckgbot };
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
