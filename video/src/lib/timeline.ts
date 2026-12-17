import type React from "react";
import { FictionNotice } from "../components/FictionNotice";
import { FPS } from "../theme";
import { clip, timeOf, type ClipName, type Sel } from "./clips";

/**
 * Satu segmen = satu blok narasi. `screen: true` pada adegan motion menandai tiruan layar aplikasi,
 * sehingga label "Data fiktif" ikut tampil seperti pada rekaman.
 */
export type SegSpec =
  | { id: string; motion: React.FC; pad?: number; min?: number; screen?: boolean }
  | { id: string; clip: ClipName; from: Sel; to: Sel };

export type Seg = SegSpec & { start: number; frames: number; recFrom?: number; recTo?: number };

export const FIKTIF = "fiktif";
export const LEAD = 0.35; // dtk sebelum narasi mulai
const TAIL = 0.55;
const f = (sec: number) => Math.round(sec * FPS);
export const LEAD_FRAMES = f(LEAD);

/**
 * Susun segmen: durasi = max(panjang potongan rekaman, panjang narasi); kelebihan waktu = gambar ditahan.
 * Kartu data fiktif (§3) disisipkan di sini, tepat setelah segmen pertama (kartu judul), jadi tidak ada
 * episode yang bisa melewatkannya. Naskah tanpa blok `fiktif` langsung gagal, di studio maupun render.
 */
export const buildTimeline = (specs: SegSpec[], durasi: Record<string, number>, narration: Record<string, string>) => {
  if (!narration[FIKTIF]) throw new Error(`naskah episode wajib memuat blok "${FIKTIF}" (rancangan §3)`);
  if (specs.some((s) => s.id === FIKTIF)) throw new Error(`blok "${FIKTIF}" disisipkan otomatis, jangan ditulis di specs`);
  const all: SegSpec[] = [specs[0], { id: FIKTIF, motion: FictionNotice, min: 3.4, pad: 0.4 }, ...specs.slice(1)];
  let cursor = 0;
  const segs: Seg[] = all.map((s) => {
    const narr = LEAD + (durasi[s.id] ?? 0) + TAIL;
    let seg: Seg;
    if ("motion" in s) {
      seg = { ...s, start: cursor, frames: f(Math.max(narr + (s.pad ?? 0.6), s.min ?? 0)) };
    } else {
      const c = clip(s.clip);
      const recFrom = timeOf(c, s.from), recTo = timeOf(c, s.to);
      seg = { ...s, start: cursor, frames: f(Math.max((recTo - recFrom) / 1000, narr)), recFrom, recTo };
    }
    cursor += seg.frames;
    return seg;
  });
  return { segs, total: cursor };
};

/** Kelompok segmen berurutan dari klip yang sama, dirender sebagai satu adegan layar. */
export const clipGroups = (segs: Seg[]) => {
  const groups: { clip: ClipName; segs: Seg[] }[] = [];
  for (const s of segs) {
    if (!("clip" in s)) continue;
    const last = groups.at(-1);
    const prevSeg = segs[segs.indexOf(s) - 1];
    if (last && last.clip === s.clip && prevSeg && "clip" in prevSeg && prevSeg.clip === s.clip) last.segs.push(s);
    else groups.push({ clip: s.clip, segs: [s] });
  }
  return groups;
};

/** Waktu rekaman (ms) untuk frame global di dalam satu kelompok. */
export const recMsIn = (segs: Seg[], frame: number) => {
  for (const s of segs) {
    if (frame < s.start + s.frames) {
      const local = (Math.max(0, frame - s.start) / FPS) * 1000;
      return Math.min(s.recFrom! + local, s.recTo!);
    }
  }
  return segs.at(-1)!.recTo!;
};

/** Narasi episode dari narasi/epN.json, sebagai peta id -> teks. */
export const narrationMap = (items: { id: string; text: string }[]) =>
  Object.fromEntries(items.map((n) => [n.id, n.text])) as Record<string, string>;

/** Frame (relatif awal segmen) saat sebuah kata diucapkan dalam narasi, perkiraan dari posisi karakter. */
export const spokenAt = (narration: Record<string, string>, durasi: Record<string, number>, id: string, word: string) => {
  const i = narration[id].indexOf(word);
  if (i < 0) throw new Error(`kata "${word}" tidak ada di narasi ${id}`);
  return LEAD_FRAMES + Math.round((i / narration[id].length) * durasi[id] * FPS);
};
