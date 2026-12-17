import { C, fontFamily } from "../theme";

/** Label kecil "Data fiktif" di pojok kiri bawah selama layar aplikasi tampil (rancangan §3, §5.4). */
export const FictionBadge: React.FC = () => (
  <div style={{
    position: "absolute", left: 28, bottom: 26, fontFamily, fontSize: 20, fontWeight: 600, color: C.mutedForeground,
    background: "rgba(255,255,255,.92)", padding: "7px 14px", borderRadius: 999, display: "flex", alignItems: "center", gap: 8,
    boxShadow: "0 0 0 1px rgba(0,0,0,.06)",
  }}>
    <div style={{ width: 8, height: 8, borderRadius: 4, background: C.mutedForeground }} />
    Data fiktif
  </div>
);
