import { Easing } from "remotion";
import type { Clip } from "./clips";

export type Cam = { z: number; cx: number; cy: number };
type Key = { t: number; cam: Cam };

const FULL_MARKS = ["dashboard", "daftar", "tersimpan", "awal", "login", "lengkap"];
const MOVE_MS = 900;
const ease = Easing.bezier(0.65, 0, 0.35, 1);
const lerp = (a: number, b: number, p: number) => a + (b - a) * p;

/** Kamera otomatis: zoom ke elemen yang sedang dikerjakan; kembali penuh saat halaman/konteks berganti. */
export const makeCamera = (c: Clip) => {
  const { width: VW, height: VH } = c.viewport;
  const full: Cam = { z: 1, cx: VW / 2, cy: VH / 2 };
  const maxZ = c.mobile ? 1.35 : 1.8;
  const keys: Key[] = [{ t: 0, cam: full }];
  for (const e of c.events) {
    if (e.type === "move") {
      const z = Math.max(1, Math.min(maxZ, 0.55 * Math.min(VW / Math.max(e.w, 1), VH / Math.max(e.h, 1))));
      keys.push({ t: e.t, cam: { z, cx: e.x + e.w / 2, cy: e.y + e.h / 2 } });
    } else if (e.type === "mark" && e.name && (FULL_MARKS.includes(e.name) || e.name.startsWith("penuh"))) {
      keys.push({ t: e.t + 200, cam: full });
    } else if (e.type === "mark" && e.name?.startsWith("form") && !c.mobile) {
      keys.push({ t: e.t + 150, cam: { z: 1.3, cx: VW / 2, cy: VH / 2 } });
    }
  }
  if (!c.mobile) keys.push({ t: c.durationMs - 1400, cam: full });
  keys.sort((a, b) => a.t - b.t);

  const clamp = (k: Cam): Cam => {
    const hw = VW / (2 * k.z), hh = VH / (2 * k.z);
    return { z: k.z, cx: Math.min(VW - hw, Math.max(hw, k.cx)), cy: Math.min(VH - hh, Math.max(hh, k.cy)) };
  };
  const starts: Cam[] = [];
  const at = (i: number, t: number): Cam => {
    const from = i === 0 ? keys[0].cam : starts[i];
    const p = Math.min(1, Math.max(0, (t - keys[i].t) / MOVE_MS));
    const to = clamp(keys[i].cam);
    const e = ease(p);
    return { z: lerp(from.z, to.z, e), cx: lerp(from.cx, to.cx, e), cy: lerp(from.cy, to.cy, e) };
  };
  for (let i = 0; i < keys.length; i++) starts[i] = i === 0 ? clamp(keys[0].cam) : at(i - 1, keys[i].t);

  return (t: number): Cam => {
    let i = 0;
    while (i + 1 < keys.length && keys[i + 1].t <= t) i++;
    return at(i, t);
  };
};

/** Posisi kursor: meluncur ke tiap target; untuk input diarahkan sedikit ke kiri seperti klik sungguhan. */
export const makeCursor = (c: Clip) => {
  const moves = c.events.filter((e) => e.type === "move").map((e) => {
    const wide = e.w > 160 && e.h < 60;
    return { t: e.t, x: wide ? e.x + Math.min(e.w * 0.25, 90) : e.x + e.w / 2, y: e.y + e.h / 2 };
  });
  const DUR = 700;
  const ez = Easing.bezier(0.45, 0, 0.2, 1);
  return (t: number) => {
    let prev = { x: c.viewport.width * 0.55, y: c.viewport.height * 0.6 };
    for (const m of moves) {
      if (t < m.t) break;
      const p = Math.min(1, (t - m.t) / DUR);
      if (p < 1) return { x: lerp(prev.x, m.x, ez(p)), y: lerp(prev.y, m.y, ez(p)) };
      prev = { x: m.x, y: m.y };
    }
    return prev;
  };
};
