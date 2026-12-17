import { AbsoluteFill, Audio, Sequence, staticFile } from "remotion";
import { clipGroups, LEAD_FRAMES, type Seg } from "../lib/timeline";
import type { ClipName } from "../lib/clips";
import { Backdrop } from "./Backdrop";
import { ClipScene, type Blur, type Callout, type Phase } from "./ClipScene";
import { FictionBadge } from "./FictionBadge";
import { Subtitle } from "./Subtitle";

/** Per klip: label peran ("CKG Bot · Petugas") dan alamat tampilan ("simpus.app/ckg-bot/patients"). */
export type ClipMeta = Record<ClipName, { role: string; url: string; callouts?: Callout[]; phases?: Phase[]; blur?: Blur[] }>;

const isScreen = (s: Seg) => "clip" in s || !!s.screen;

/**
 * Rangkai segmen episode: adegan motion, adegan layar per klip, narasi + subtitle per segmen.
 * Kartu data fiktif sudah disisipkan buildTimeline; label "Data fiktif" dipasang di sini untuk setiap
 * segmen layar (rekaman atau tiruan layar), jadi episode tidak bisa melewatkannya.
 */
export const Episode: React.FC<{ episode: string; segs: Seg[]; narration: Record<string, string>; durasi: Record<string, number>; meta?: ClipMeta }> = ({ episode, segs, narration, durasi, meta = {} }) => (
  <AbsoluteFill>
    <Backdrop />
    {segs.map((s) => {
      if (!("motion" in s)) return null;
      const M = s.motion;
      return <Sequence key={s.id} from={s.start} durationInFrames={s.frames}><M /></Sequence>;
    })}
    {clipGroups(segs).map((g) => {
      const start = g.segs[0].start;
      const end = g.segs.at(-1)!.start + g.segs.at(-1)!.frames;
      const m = meta[g.clip];
      if (!m) throw new Error(`klip ${g.clip}: role/url belum diisi di meta episode`);
      return (
        <Sequence key={`${g.clip}-${start}`} from={start} durationInFrames={end - start}>
          <ClipScene name={g.clip} segs={g.segs} offset={start} role={m.role} url={m.url} callouts={m.callouts} phases={m.phases} blur={m.blur} />
        </Sequence>
      );
    })}
    {segs.filter(isScreen).map((s) => (
      <Sequence key={`b-${s.id}`} from={s.start} durationInFrames={s.frames}><FictionBadge /></Sequence>
    ))}
    {segs.map((s) => {
      if (!narration[s.id]) throw new Error(`segmen ${s.id} tidak punya teks di narasi/${episode}.json`);
      if (durasi[s.id] === undefined) throw new Error(`narasi ${episode}/${s.id}.wav belum dibuat: npm run narasi -- ${episode} ${s.id}`);
      return (
        <Sequence key={`n-${s.id}`} from={s.start + LEAD_FRAMES} durationInFrames={s.frames - LEAD_FRAMES}>
          <Audio src={staticFile(`narasi/${episode}/${s.id}.wav`)} />
          <Subtitle text={narration[s.id]} seconds={durasi[s.id]} bottom={isScreen(s) ? 26 : 60} />
        </Sequence>
      );
    })}
  </AbsoluteFill>
);
