import { Check, ChevronRight, Download, GitMerge, ScanSearch, Send, UserPlus } from "lucide-react";
import { C, card, fontFamily } from "../theme";

/** Lima langkah CKG Bot (rancangan §1). Dipakai di Ep. 0 dan Ep. 2. */
export const FLOW_STEPS = [
  { icon: Download, title: "Tarik dari SIMPUS", text: "Kunjungan CKG yang dicatat petugas" },
  { icon: ScanSearch, title: "Baca ASIK", text: "Data pasien yang sudah ada di ASIK" },
  { icon: GitMerge, title: "Gabungkan", text: "Cocokkan NIK dan tanggal, cek konflik dan batas wajar" },
  { icon: Send, title: "Isi ASIK", text: "Pemeriksaan dikirim ke ASIK" },
  { icon: UserPlus, title: "Daftarkan", text: "Pasien baru didaftarkan ke ASIK" },
];

/**
 * Diagram alur. `active` = indeks langkah yang disorot (-1: tidak ada; FLOW_STEPS.length: semua selesai).
 * Langkah sebelum `active` diberi tanda centang; langkah sesudahnya diredupkan.
 * `hl` (0..1) = kemajuan animasi sorotan, `enter(i)` (0..1) = kemajuan muncul tiap kartu.
 */
export const FlowDiagram: React.FC<{ active: number; hl?: number; enter?: (i: number) => number }> = ({ active, hl = 1, enter = () => 1 }) => (
  <div style={{ display: "flex", alignItems: "stretch", gap: 0, fontFamily }}>
    {FLOW_STEPS.map((st, i) => {
      const Icon = st.icon;
      const on = i === active;
      const done = active >= 0 && i < active;
      const dim = active >= 0 && i > active && active < FLOW_STEPS.length;
      const p = enter(i);
      const k = on ? hl : 0;
      return (
        <div key={st.title} style={{ display: "flex", alignItems: "center" }}>
          {i > 0 && <ChevronRight size={36} color={C.mutedForeground} style={{ margin: "0 10px", opacity: p * (dim ? 0.35 : 0.8) }} />}
          <div style={{
            ...card, width: 280, height: 330, padding: "30px 28px", boxSizing: "border-box", position: "relative",
            opacity: p * (dim ? 0.45 : 1), transform: `translateY(${(1 - p) * 30 - k * 10}px)`,
            boxShadow: on ? `0 0 0 ${3 * k}px ${C.primary}, 0 12px 32px rgba(0,0,0,.08)` : card.boxShadow,
          }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <div style={{ width: 68, height: 68, borderRadius: 18, background: on ? C.primary : C.primarySoft, display: "grid", placeItems: "center" }}>
                <Icon size={36} color={on ? "white" : C.primary} strokeWidth={2.1} />
              </div>
              {done || active >= FLOW_STEPS.length
                ? <div style={{ width: 40, height: 40, borderRadius: 20, background: C.successSoft, display: "grid", placeItems: "center" }}><Check size={24} color={C.success} strokeWidth={3} /></div>
                : <div style={{ fontSize: 44, fontWeight: 700, color: C.secondary }}>{i + 1}</div>}
            </div>
            <div style={{ fontSize: 31, fontWeight: 700, marginTop: 30, color: C.foreground, letterSpacing: -0.5, lineHeight: 1.15 }}>{st.title}</div>
            <div style={{ fontSize: 23, marginTop: 12, color: C.mutedForeground, lineHeight: 1.4 }}>{st.text}</div>
          </div>
        </div>
      );
    })}
  </div>
);
