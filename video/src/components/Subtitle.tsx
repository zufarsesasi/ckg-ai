import { interpolate, useCurrentFrame } from "remotion";
import { FPS, fontFamily } from "../theme";

/** Subtitle per kalimat, waktunya dibagi menurut panjang teks. */
export const Subtitle: React.FC<{ text: string; seconds: number; bottom?: number }> = ({ text, seconds, bottom = 54 }) => {
  const frame = useCurrentFrame();
  const parts = text.match(/[^.!?]+[.!?]?/g)!.map((s) => s.trim()).filter(Boolean);
  const total = parts.reduce((a, p) => a + p.length, 0);
  const t = frame / FPS;
  let acc = 0;
  let idx = parts.length - 1;
  for (let i = 0; i < parts.length; i++) {
    acc += (parts[i].length / total) * seconds;
    if (t < acc) { idx = i; break; }
  }
  if (t > seconds + 0.4) return null;
  const opacity = interpolate(frame, [0, 6], [0, 1], { extrapolateRight: "clamp" });
  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom, display: "flex", justifyContent: "center", opacity }}>
      <div style={{ maxWidth: 1320, padding: "12px 26px", borderRadius: 14, background: "rgba(29,29,31,.86)", color: "white", fontFamily, fontSize: 32, fontWeight: 500, lineHeight: 1.35, textAlign: "center" }}>
        {parts[idx]}
      </div>
    </div>
  );
};
