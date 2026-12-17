import { AbsoluteFill, Freeze, interpolate, OffthreadVideo, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { clip as getClip, findEvent, timeOf, type ClipName, type Sel } from "../lib/clips";
import { makeCamera, makeCursor } from "../lib/camera";
import { recMsIn, type Seg } from "../lib/timeline";
import { C, FPS, fontFamily } from "../theme";
import { BrowserFrame, TOOLBAR_H } from "./BrowserFrame";

/** Pergantian label peran / alamat tampilan di tengah klip (mis. Keluar dari CKG Bot kembali ke SIMPUS). */
export type Phase = { from: Exclude<Sel, "start" | "end">; role?: string; url?: string };
/**
 * Area yang disamarkan (mis. logo instansi asli di header SIMPUS, rancangan §5.4). Letaknya dari event "region"
 * yang dicatat perekam (`r.region`); aktif dari `from` (bawaan: saat region dicatat) sampai `to` (bawaan: akhir klip).
 * Digambar di dalam lapisan yang di-zoom kamera, jadi ikut bergerak bersama rekaman. Region yang tidak tercatat dilewati.
 */
export type Blur = { region: string; from?: Sel; to?: Sel; pad?: number };

export type Callout = { at: Exclude<Sel, "start" | "end">; anchor?: { ev: "move" | "typed" | "click"; label: string; nth?: number }; ms?: number; text: string };

/** Lebar layar rekaman di kanvas 1920×1080; menyisakan ruang untuk subtitle dan label "Data fiktif". */
export const SCREEN_W = 1520;

const Cursor: React.FC<{ x: number; y: number }> = ({ x, y }) => (
  <svg width={26} height={34} viewBox="0 0 26 34" style={{ position: "absolute", left: x - 3, top: y - 2, overflow: "visible", filter: "drop-shadow(0 2px 3px rgba(0,0,0,.3))" }}>
    <path d="M3 2 L3 26 L9.5 20 L14 31 L18 29.5 L13.6 18.6 L22 18.6 Z" fill={C.foreground} stroke="white" strokeWidth={2} strokeLinejoin="round" />
  </svg>
);

/** Rekaman layar desktop di dalam bingkai browser, dengan kamera, kursor, sorotan, dan label. */
export const ClipScene: React.FC<{ name: ClipName; segs: Seg[]; offset: number; role: string; url: string; callouts?: Callout[]; phases?: Phase[]; blur?: Blur[] }> = ({ name, segs, offset, role: role0, url: url0, callouts = [], phases = [], blur = [] }) => {
  const c = getClip(name);
  const local = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = recMsIn(segs, local + offset);
  let role = role0, url = url0;
  for (const ph of [...phases].sort((a, b) => timeOf(c, a.from) - timeOf(c, b.from))) {
    if (t < timeOf(c, ph.from)) break;
    role = ph.role ?? role;
    url = ph.url ?? url;
  }
  const blurs = blur.flatMap((b) => {
    const e = c.events.find((ev) => ev.type === "region" && ev.label === b.region);
    if (!e) return [];
    const from = b.from ? timeOf(c, b.from) : e.t, to = b.to ? timeOf(c, b.to) : Infinity;
    return t >= from && t < to ? [{ ...e, pad: b.pad ?? 6 }] : [];
  });
  const cam = makeCamera(c)(t);
  const cur = makeCursor(c)(t);
  const VW = c.viewport.width, VH = c.viewport.height;

  const enter = spring({ frame: local, fps, config: { damping: 200 } });
  const exit = interpolate(local, [durationInFrames - 12, durationInFrames], [1, 0], { extrapolateLeft: "clamp" });

  const SCREEN_H = (SCREEN_W * VH) / VW;
  const scale = (SCREEN_W / VW) * cam.z;
  const tx = SCREEN_W / 2 - cam.cx * scale;
  const ty = SCREEN_H / 2 - cam.cy * scale;

  const focusSpans = c.events.filter((e) => e.type === "focus").map((e) => {
    const next = c.events.find((n) => n.t > e.t + 20 && (n.type === "move" || n.type === "click" || (n.type === "mark" && n.name === "selesai")));
    return { ...e, end: next ? next.t : Infinity };
  });
  const clicks = c.events.filter((e) => e.type === "click");

  return (
    <AbsoluteFill style={{ alignItems: "center", fontFamily, paddingTop: (1080 - SCREEN_H - TOOLBAR_H) / 2 - 24 }}>
      <BrowserFrame url={url} role={role} width={SCREEN_W} style={{ opacity: enter * exit, transform: `translateY(${(1 - enter) * 50}px) scale(${0.95 + 0.05 * enter})` }}>
        <div style={{ position: "relative", width: SCREEN_W, height: SCREEN_H, overflow: "hidden", background: "white" }}>
          <div style={{ position: "absolute", left: 0, top: 0, width: VW, height: VH, transformOrigin: "0 0", transform: `translate(${tx}px, ${ty}px) scale(${scale})` }}>
            <Freeze frame={Math.round((t / 1000) * FPS)}>
              <OffthreadVideo src={staticFile(`rekaman/${name}.mp4`)} muted style={{ width: VW, height: VH, display: "block" }} />
            </Freeze>
            {blurs.map((b) => (
              <div key={b.label} style={{ position: "absolute", left: b.x - b.pad, top: b.y - b.pad, width: b.w + 2 * b.pad, height: b.h + 2 * b.pad, borderRadius: 10, backdropFilter: "blur(12px) saturate(.6)", background: "rgba(235,235,240,.55)" }} />
            ))}
            {focusSpans.filter((f) => t >= f.t && t < f.end).map((f) => (
              <div key={f.t} style={{ position: "absolute", left: f.x - 5, top: f.y - 5, width: f.w + 10, height: f.h + 10, borderRadius: 12, border: `3px solid ${C.primary}`, opacity: Math.min(1, (t - f.t) / 300) }} />
            ))}
            {callouts.map((co, i) => {
              const start = findEvent(c, co.at).t;
              const end = start + (co.ms ?? 3200);
              if (t < start || t >= end) return null;
              const a = co.anchor ? findEvent(c, co.anchor) : findEvent(c, co.at);
              const p = Math.min(1, (t - start) / 250) * Math.min(1, (end - t) / 250);
              // Rata kanan dengan target; bila label akan terpotong di tepi kiri layar, rata kiri.
              const leftAlign = a.x + a.w - (co.text.length * 6.4 + 18) < 8;
              return (
                <div key={i} style={{ position: "absolute", left: leftAlign ? a.x : a.x + a.w, top: a.y - 6, transform: `translate(${leftAlign ? 0 : -100}%, -100%) translateY(${(1 - p) * 6}px)`, opacity: p, background: C.primary, color: "white", fontWeight: 600, fontSize: 11, padding: "4px 9px", borderRadius: 7, whiteSpace: "nowrap" }}>
                  {co.text}
                </div>
              );
            })}
            {clicks.filter((k) => t >= k.t && t < k.t + 450).map((k) => {
              const p = (t - k.t) / 450;
              const R = 22;
              return <div key={k.t} style={{ position: "absolute", left: cur.x - R * p, top: cur.y - R * p, width: 2 * R * p, height: 2 * R * p, borderRadius: "50%", border: `2px solid ${C.primary}`, background: "rgba(0,113,227,.18)", opacity: 1 - p }} />;
            })}
            <Cursor x={cur.x} y={cur.y} />
          </div>
        </div>
      </BrowserFrame>
    </AbsoluteFill>
  );
};
