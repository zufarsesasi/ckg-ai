import { C, fontFamily } from "../theme";

/** Label peran, mis. "CKG Bot · Petugas" atau "SIMPUS · Petugas" (rancangan §5.4). */
export const RoleBadge: React.FC<{ label: string; size?: number; style?: React.CSSProperties }> = ({ label, size = 17, style }) => (
  <div style={{ fontFamily, fontSize: size, fontWeight: 600, color: C.primary, background: C.primarySoft, padding: "6px 14px", borderRadius: 999, whiteSpace: "nowrap", ...style }}>
    {label}
  </div>
);
