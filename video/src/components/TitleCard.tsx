import { AbsoluteFill, interpolate } from "remotion";
import { C, fontFamily } from "../theme";
import { BrandMark } from "./BrandMark";
import { useScene } from "./fade";

export const TitleCard: React.FC<{ episode: string; title: string[]; sub: React.ReactNode; audience: string }> = ({ episode, title, sub, audience }) => {
  const { s, out } = useScene();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, padding: "0 200px", justifyContent: "center", opacity: out }}>
      <div style={{ display: "flex", alignItems: "center", gap: 20, opacity: s(0), transform: `translateY(${(1 - s(0)) * 20}px)` }}>
        <BrandMark size={60} />
        <div style={{ fontSize: 30, fontWeight: 600 }}>Seri Tutorial CKG Bot</div>
        <div style={{ fontSize: 24, fontWeight: 600, color: C.primary, background: C.primarySoft, padding: "6px 16px", borderRadius: 999, marginLeft: 6 }}>{episode}</div>
      </div>
      <div style={{ height: 5, width: interpolate(s(4), [0, 1], [0, 160]), background: C.primary, borderRadius: 3, margin: "44px 0 36px" }} />
      <div style={{ fontSize: 108, fontWeight: 700, lineHeight: 1.04, letterSpacing: -3, opacity: s(8), transform: `translateY(${(1 - s(8)) * 36}px)` }}>
        {title.map((l) => <div key={l}>{l}</div>)}
      </div>
      <div style={{ marginTop: 36, fontSize: 36, color: C.mutedForeground, opacity: s(16) }}>{sub}</div>
      <div style={{ marginTop: 28, fontSize: 24, color: C.mutedForeground, opacity: s(22) }}>Untuk: <span style={{ color: C.foreground, fontWeight: 600 }}>{audience}</span></div>
    </AbsoluteFill>
  );
};
