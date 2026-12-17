import { Info } from "lucide-react";
import { AbsoluteFill } from "remotion";
import { C, card, fontFamily } from "../theme";
import { useScene } from "./fade";

export const FICTION_TEXT =
  "Seluruh nama, NIK, puskesmas, akun, dan data pemeriksaan dalam video ini fiktif. Kemiripan dengan orang atau instansi sebenarnya hanyalah kebetulan.";

/** Kartu pembuka pernyataan data fiktif (rancangan §3). Disisipkan otomatis oleh buildTimeline. */
export const FictionNotice: React.FC = () => {
  const { s, out } = useScene();
  const p = s(0);
  return (
    <AbsoluteFill style={{ fontFamily, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ ...card, width: 1180, padding: "56px 64px", display: "flex", gap: 36, alignItems: "flex-start", opacity: p, transform: `translateY(${(1 - p) * 24}px)` }}>
        <div style={{ width: 64, height: 64, flex: "none", borderRadius: 18, background: C.primarySoft, display: "grid", placeItems: "center" }}>
          <Info size={36} color={C.primary} strokeWidth={2.25} />
        </div>
        <div style={{ fontSize: 40, lineHeight: 1.42, fontWeight: 500, color: C.foreground, letterSpacing: -0.4 }}>{FICTION_TEXT}</div>
      </div>
    </AbsoluteFill>
  );
};
