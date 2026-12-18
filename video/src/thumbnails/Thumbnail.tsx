import {
  ArrowDown, ArrowRight, Check, Clock, Eye, GitMerge, Hospital, KeyRound, Link, MapPin, Pause, ScanSearch, Send,
  ShieldCheck, TriangleAlert, User, UserPlus, Users, Download, type LucideIcon,
} from "lucide-react";
import { AbsoluteFill } from "remotion";
import { BrandMark } from "../components/BrandMark";
import { C, card, fontFamily } from "../theme";

/** Ukuran thumbnail YouTube. */
export const TW = 1280;
export const TH = 720;

type Role = "petugas" | "pemantau" | "admin" | "semua";
const ROLE: Record<Role, { label: string; icon: LucideIcon }> = {
  petugas: { label: "Petugas Puskesmas", icon: User },
  pemantau: { label: "Pemantau", icon: Eye },
  admin: { label: "Admin", icon: ShieldCheck },
  semua: { label: "Semua peran", icon: Users },
};

// ---------- potongan visual (netral, bukan tiruan SIMPUS/ASIK) ----------
type Tone = "primary" | "success" | "warning" | "destructive" | "secondary";
const TONE: Record<Tone, [string, string]> = {
  primary: [C.primarySoft, C.primary],
  success: [C.successSoft, C.success],
  warning: [C.warningSoft, C.warning],
  destructive: [C.destructiveSoft, C.destructive],
  secondary: [C.secondary, C.foreground],
};

const Pill: React.FC<{ text: string; tone: Tone; size?: number; icon?: LucideIcon }> = ({ text, tone, size = 28, icon: Icon }) => {
  const [bg, fg] = TONE[tone];
  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: size * 0.3, fontSize: size, fontWeight: 600, color: fg, background: bg, padding: `${size * 0.22}px ${size * 0.6}px`, borderRadius: 999, whiteSpace: "nowrap" }}>
      {Icon && <Icon size={size * 0.95} color={fg} strokeWidth={2.4} />}
      {text}
    </div>
  );
};

const Tick: React.FC<{ size?: number; tone?: Tone }> = ({ size = 44, tone = "success" }) => {
  const [bg, fg] = TONE[tone];
  return (
    <div style={{ width: size, height: size, flex: "none", borderRadius: size / 2, background: bg, display: "grid", placeItems: "center" }}>
      <Check size={size * 0.6} color={fg} strokeWidth={3} />
    </div>
  );
};

const IconTile: React.FC<{ icon: LucideIcon; size?: number; solid?: boolean; tone?: Tone }> = ({ icon: Icon, size = 64, solid, tone = "primary" }) => {
  const [bg, fg] = TONE[tone];
  return (
    <div style={{ width: size, height: size, flex: "none", borderRadius: size * 0.27, background: solid ? fg : bg, display: "grid", placeItems: "center" }}>
      <Icon size={size * 0.52} color={solid ? "white" : fg} strokeWidth={2.2} />
    </div>
  );
};

/** Garis isian abu: kesan "formulir" tanpa meniru tampilan aplikasi mana pun. */
const Lines: React.FC<{ widths: number[]; check?: boolean }> = ({ widths, check }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
    {widths.map((w, i) => (
      <div key={i} style={{ display: "flex", gap: 12, alignItems: "center" }}>
        <div style={{ width: 70, height: 12, borderRadius: 6, background: C.secondary }} />
        <div style={{ height: 24, flex: w, borderRadius: 7, background: C.muted, boxShadow: `inset 0 0 0 1px ${C.border}` }} />
        {check && <Tick size={28} />}
      </div>
    ))}
  </div>
);

const Row: React.FC<{ icon: LucideIcon; label: string; right: React.ReactNode; tone?: Tone }> = ({ icon, label, right, tone }) => (
  <div style={{ display: "flex", alignItems: "center", gap: 16, background: C.muted, borderRadius: 20, padding: "18px 20px" }}>
    <IconTile icon={icon} size={60} tone={tone} />
    <div style={{ flex: 1, fontSize: 30, fontWeight: 600, letterSpacing: -0.4, whiteSpace: "nowrap" }}>{label}</div>
    {right}
  </div>
);

const Toggle: React.FC = () => (
  <div style={{ width: 76, height: 44, borderRadius: 22, background: C.success, position: "relative", flex: "none" }}>
    <div style={{ position: "absolute", right: 4, top: 4, width: 36, height: 36, borderRadius: 18, background: "white" }} />
  </div>
);

// ---------- visual per episode (isi kartu kanan, 520×520) ----------
const Ep0Visual = () => (
  <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", height: "100%", gap: 44 }}>
    <BrandMark size={190} />
    <div style={{ display: "flex", alignItems: "center", gap: 22, fontSize: 46, fontWeight: 700, letterSpacing: -1 }}>
      <span style={{ color: C.mutedForeground, textDecoration: "line-through", textDecorationThickness: 5 }}>Catat 2×</span>
      <ArrowRight size={44} color={C.mutedForeground} strokeWidth={2.6} />
      <span style={{ color: C.primary }}>Catat 1×</span>
    </div>
  </div>
);

const Ep1Visual = () => (
  <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%", gap: 26 }}>
    <Row icon={KeyRound} label="Kredensial ASIK" right={<Tick />} />
    <Row icon={MapPin} label="Alamat default" right={<Tick />} />
    <Row icon={Clock} label="Jadwal otomatis" right={<Toggle />} />
  </div>
);

const SystemBox: React.FC<{ name: string; pill: React.ReactNode; check?: boolean }> = ({ name, pill, check }) => (
  <div style={{ background: C.muted, borderRadius: 22, padding: "22px 26px" }}>
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 18 }}>
      <div style={{ fontSize: 40, fontWeight: 700, letterSpacing: -0.8 }}>{name}</div>
      {pill}
    </div>
    <Lines widths={[0.9, 0.65]} check={check} />
  </div>
);

const Ep2Visual = () => (
  <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%" }}>
    <SystemBox name="SIMPUS" pill={<Pill text="Catat sekali" tone="primary" />} />
    <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 18, margin: "16px 0" }}>
      <ArrowDown size={40} color={C.mutedForeground} strokeWidth={2.6} />
      <BrandMark size={56} />
      <ArrowDown size={40} color={C.mutedForeground} strokeWidth={2.6} />
    </div>
    <SystemBox name="ASIK" pill={<Pill text="Terisi otomatis" tone="success" />} check />
  </div>
);

const Ep3Visual = () => (
  <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%", gap: 22 }}>
    <div style={{ background: C.muted, borderRadius: 22, padding: "20px 26px" }}>
      <div style={{ fontSize: 28, fontWeight: 600, color: C.mutedForeground }}>Tinggi badan</div>
      <div style={{ display: "flex", alignItems: "center", gap: 18, marginTop: 6, fontSize: 52, fontWeight: 700, letterSpacing: -1 }}>
        <span style={{ color: C.mutedForeground }}>150</span>
        <span style={{ color: C.mutedForeground, fontSize: 40 }}>≠</span>
        <span>158</span>
        <div style={{ flex: 1 }} />
        <Pill text="Konflik" tone="secondary" />
      </div>
    </div>
    <div style={{ background: C.warningSoft, borderRadius: 22, padding: "22px 26px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, fontSize: 30, fontWeight: 700, color: C.warning }}>
        <TriangleAlert size={34} color={C.warning} strokeWidth={2.4} /> Di luar batas wajar
      </div>
      <div style={{ fontSize: 28, fontWeight: 600, color: C.mutedForeground, marginTop: 14 }}>Berat badan</div>
      <div style={{ fontSize: 104, fontWeight: 700, letterSpacing: -4, lineHeight: 1.05, color: C.destructive, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>6 kg</div>
      <div style={{ fontSize: 28, fontWeight: 600, color: C.destructive, marginTop: 10 }}>Tidak dikirim ke ASIK</div>
    </div>
  </div>
);

// Status pasien seperti di Pasien CKG (warna badge sama dengan aplikasi): Cocok = success, Hanya SIMPUS = secondary, Hanya ASIK = warning.
const STATUS: { label: string; tone: Tone; fg: string; bg: string }[] = [
  { label: "Cocok", tone: "success", fg: "white", bg: C.success },
  { label: "Hanya SIMPUS", tone: "secondary", fg: C.foreground, bg: C.secondary },
  { label: "Hanya ASIK", tone: "warning", fg: "white", bg: C.warning },
];
/** Jumlah pasien fiktif per puskesmas: [Cocok, Hanya SIMPUS, Hanya ASIK]. */
const PKM: { name: string; n: [number, number, number] }[] = [
  { name: "Sukamaju", n: [14, 2, 1] },
  { name: "Mekarsari", n: [22, 3, 2] },
  { name: "Sindangsari", n: [15, 4, 2] },
  { name: "Cibening", n: [5, 13, 1] },
];

const Ep4Visual = () => (
  <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%", gap: 22 }}>
    <div style={{ display: "flex", gap: 8, marginBottom: 4 }}>
      {STATUS.map((st) => <Pill key={st.label} text={st.label} tone={st.tone} size={20} />)}
    </div>
    {PKM.map((p) => {
      const total = p.n[0] + p.n[1] + p.n[2];
      return (
        <div key={p.name}>
          <div style={{ display: "flex", alignItems: "center", gap: 14, fontSize: 32, fontWeight: 600, letterSpacing: -0.4, marginBottom: 10 }}>
            <Hospital size={32} color={C.mutedForeground} strokeWidth={2.2} />{p.name}
          </div>
          <div style={{ display: "flex", gap: 4, height: 34 }}>
            {p.n.map((v, i) => (
              <div key={i} style={{ flex: `${Math.max(v / total, 0.09)} 0 0`, borderRadius: 8, background: STATUS[i].bg, color: STATUS[i].fg, fontSize: 20, fontWeight: 700, display: "grid", placeItems: "center", fontVariantNumeric: "tabular-nums" }}>{v}</div>
            ))}
          </div>
        </div>
      );
    })}
  </div>
);

const Ep5Visual = () => (
  <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%", gap: 16 }}>
    <div style={{ display: "flex", alignItems: "center", gap: 18, marginBottom: 8 }}>
      <IconTile icon={Hospital} size={72} solid />
      <div style={{ fontSize: 38, fontWeight: 700, letterSpacing: -0.8 }}>Puskesmas</div>
    </div>
    <Row icon={Link} label="Tautan SIMPUS" right={<Tick />} />
    <Row icon={KeyRound} label="Kredensial ASIK" right={<Tick />} />
    <Row icon={Pause} tone="warning" label="Login ASIK" right={<Pill text="Dijeda" tone="warning" size={26} />} />
  </div>
);

const STEPS: { icon: LucideIcon; label: string }[] = [
  { icon: Download, label: "Tarik SIMPUS" },
  { icon: ScanSearch, label: "Baca ASIK" },
  { icon: GitMerge, label: "Gabungkan" },
  { icon: Send, label: "Isi ASIK" },
  { icon: UserPlus, label: "Daftarkan" },
];

const Ep6Visual = () => (
  <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%", gap: 12 }}>
    {STEPS.map((s, i) => {
      const done = i < 3;
      const on = i === 3;
      return (
        <div key={s.label} style={{ display: "flex", alignItems: "center", gap: 20, borderRadius: 18, padding: "10px 18px", background: on ? C.primarySoft : "transparent", opacity: i > 3 ? 0.5 : 1 }}>
          <IconTile icon={s.icon} size={60} solid={on} />
          <div style={{ fontSize: 26, fontWeight: 700, color: C.mutedForeground, width: 22, fontVariantNumeric: "tabular-nums" }}>{i + 1}</div>
          <div style={{ flex: 1, fontSize: 34, fontWeight: 600, letterSpacing: -0.5 }}>{s.label}</div>
          {done && <Tick size={40} />}
        </div>
      );
    })}
  </div>
);

const FaqVisual = () => (
  <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", height: "100%", gap: 40 }}>
    <div style={{ width: 230, height: 230, borderRadius: 115, background: C.primary, display: "grid", placeItems: "center", color: "white", fontSize: 170, fontWeight: 700, lineHeight: 1 }}>?</div>
    <Pill text="10 pertanyaan" tone="primary" size={34} />
  </div>
);

// ---------- data seri ----------
export const THUMBS: { id: string; num: string; numSize?: number; title: string[]; role: Role; visual: React.FC }[] = [
  { id: "ep0", num: "Pengantar", numSize: 112, title: ["Apa itu", "CKG Bot?"], role: "semua", visual: Ep0Visual },
  { id: "ep1", num: "Ep. 1", title: ["Masuk dan", "Siapkan Puskesmas"], role: "petugas", visual: Ep1Visual },
  { id: "ep2", num: "Ep. 2", title: ["Catat Sekali,", "ASIK Terisi"], role: "petugas", visual: Ep2Visual },
  { id: "ep3", num: "Ep. 3", title: ["Konflik dan", "Batas Wajar"], role: "petugas", visual: Ep3Visual },
  { id: "ep4", num: "Ep. 4", title: ["Pantau Semua", "Puskesmas"], role: "pemantau", visual: Ep4Visual },
  { id: "ep5", num: "Ep. 5", title: ["Kelola", "Puskesmas"], role: "admin", visual: Ep5Visual },
  { id: "ep6", num: "Ep. 6", title: ["Jalankan dan", "Pantau Proses"], role: "admin", visual: Ep6Visual },
  { id: "faq", num: "FAQ", title: ["Tanya Jawab dan", "Troubleshooting"], role: "semua", visual: FaqVisual },
];

// ---------- template ----------
export const Thumbnail: React.FC<{ id: string }> = ({ id }) => {
  const t = THUMBS.find((x) => x.id === id);
  if (!t) throw new Error(`Thumbnail tidak dikenal: ${id}`);
  const role = ROLE[t.role];
  const RoleIcon = role.icon;
  const Visual = t.visual;
  return (
    <AbsoluteFill style={{ background: C.background, fontFamily, color: C.foreground }}>
      {/* kolom kiri: merek, nomor, judul, peran */}
      <div style={{ position: "absolute", left: 72, top: 64, bottom: 96, width: 600, display: "flex", flexDirection: "column" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <BrandMark size={60} />
          <div style={{ fontSize: 34, fontWeight: 700, letterSpacing: -0.5 }}>CKG Bot</div>
        </div>
        <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "center" }}>
          <div style={{ fontSize: t.numSize ?? 150, fontWeight: 700, letterSpacing: -6 * ((t.numSize ?? 150) / 150), whiteSpace: "nowrap", lineHeight: 0.95, color: C.primary }}>{t.num}</div>
          <div style={{ marginTop: 26, fontSize: 62, fontWeight: 700, letterSpacing: -2, lineHeight: 1.06 }}>
            {t.title.map((l) => <div key={l}>{l}</div>)}
          </div>
        </div>
        <div style={{ display: "flex" }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 12, fontSize: 34, fontWeight: 600, color: C.primary, background: C.primarySoft, padding: "10px 24px 10px 18px", borderRadius: 999 }}>
            <RoleIcon size={34} color={C.primary} strokeWidth={2.4} />
            {role.label}
          </div>
        </div>
      </div>
      {/* kartu kanan: satu visual per episode */}
      <div style={{ ...card, position: "absolute", right: 64, top: 64, width: 520, height: 560, padding: 34, boxSizing: "border-box" }}>
        <Visual />
      </div>
    </AbsoluteFill>
  );
};
