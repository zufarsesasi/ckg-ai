import { Check } from "lucide-react";
import { AbsoluteFill } from "remotion";
import { C, card, fontFamily } from "../theme";
import { useScene } from "./fade";

export const Recap: React.FC<{ steps: string[]; nextTitle: string; nextSub: string }> = ({ steps, nextTitle, nextSub }) => {
  const { s, out } = useScene();
  const nextAt = 10 + steps.length * 7;
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, flexDirection: "row", alignItems: "center", padding: "0 180px", gap: 90, opacity: out }}>
      <div style={{ flex: 1 }}>
        <div style={{ fontSize: 56, fontWeight: 700, letterSpacing: -1.2, opacity: s(0) }}>Rangkuman</div>
        <div style={{ marginTop: 40, display: "flex", flexDirection: "column", gap: 26 }}>
          {steps.map((t, i) => {
            const p = s(6 + i * 7);
            return (
              <div key={t} style={{ display: "flex", alignItems: "center", gap: 22, opacity: p, transform: `translateX(${(1 - p) * -24}px)` }}>
                <div style={{ width: 48, height: 48, flex: "none", borderRadius: 24, background: C.successSoft, display: "grid", placeItems: "center", transform: `scale(${s(12 + i * 7, 12)})` }}>
                  <Check size={28} color={C.success} strokeWidth={3} />
                </div>
                <div style={{ fontSize: 36, fontWeight: 500 }}>{t}</div>
              </div>
            );
          })}
        </div>
      </div>
      <div style={{ ...card, width: 520, padding: 44, opacity: s(nextAt), transform: `translateY(${(1 - s(nextAt)) * 24}px)` }}>
        <div style={{ fontSize: 24, fontWeight: 600, color: C.mutedForeground }}>Berikutnya · {nextSub}</div>
        <div style={{ fontSize: 46, fontWeight: 700, marginTop: 14, lineHeight: 1.12, letterSpacing: -0.8 }}>{nextTitle}</div>
      </div>
    </AbsoluteFill>
  );
};
