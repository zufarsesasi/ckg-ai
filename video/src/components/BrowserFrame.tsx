import { Lock } from "lucide-react";
import { C, fontFamily } from "../theme";
import { RoleBadge } from "./RoleBadge";

export const TOOLBAR_H = 50;

/** Bingkai browser netral: alamat tampilan (mis. simpus.app/ckg-bot/patients) dan label peran di kanan. */
export const BrowserFrame: React.FC<{ url: string; role?: string; width: number; children: React.ReactNode; scale?: number; style?: React.CSSProperties }> = ({ url, role, width, children, scale = 1, style }) => (
  <div style={{ width, borderRadius: 16 * scale, overflow: "hidden", background: C.card, fontFamily, boxShadow: "0 0 0 1px rgba(0,0,0,.06), 0 18px 50px rgba(0,0,0,.10)", ...style }}>
    <div style={{ height: TOOLBAR_H * scale, background: C.muted, borderBottom: `1px solid ${C.border}`, display: "flex", alignItems: "center", padding: `0 ${18 * scale}px`, gap: 16 * scale }}>
      <div style={{ display: "flex", gap: 8 * scale }}>
        {[0, 1, 2].map((i) => <div key={i} style={{ width: 13 * scale, height: 13 * scale, borderRadius: 7 * scale, background: "#d2d2d7" }} />)}
      </div>
      <div style={{ flex: 1, height: 32 * scale, borderRadius: 9 * scale, background: C.card, display: "flex", alignItems: "center", gap: 8 * scale, padding: `0 ${14 * scale}px`, fontSize: 18 * scale, color: C.mutedForeground, minWidth: 0 }}>
        <Lock size={15 * scale} color={C.mutedForeground} />
        <span style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{url}</span>
      </div>
      {role && <RoleBadge label={role} size={17 * scale} />}
    </div>
    {children}
  </div>
);
