import { loadFont } from "@remotion/google-fonts/Inter";

// Mesin render tidak punya SF Pro; Inter paling dekat dengan system font stack aplikasi.
export const { fontFamily } = loadFont("normal", { weights: ["400", "500", "600", "700"], subsets: ["latin"] });

/** Token warna CKG Bot, sama dengan frontend-internal/app/globals.css (mode terang), CLAUDE.md §7.16. */
export const C = {
  background: "#f5f5f7",
  foreground: "#1d1d1f",
  card: "#ffffff",
  primary: "#0071e3",
  primarySoft: "#e8f1fc",
  secondary: "#e8e8ed",
  muted: "#f2f2f5",
  mutedForeground: "#6e6e73",
  border: "#e3e3e8",
  success: "#1d7d36",
  successSoft: "#e7f5eb",
  warning: "#a64b00",
  warningSoft: "#fdf1e3",
  destructive: "#d70015",
  destructiveSoft: "#fdecee",
  info: "#0066cc",
  infoSoft: "#e8f1fc",
};

/** Kartu putih tanpa border, bayangan lembut (--shadow-card). */
export const card: React.CSSProperties = {
  background: C.card,
  borderRadius: 28,
  boxShadow: "0 1px 2px rgba(0,0,0,.04), 0 0 0 1px rgba(0,0,0,.04), 0 8px 24px rgba(0,0,0,.04)",
};

export const FPS = 30;
export const W = 1920;
export const H = 1080;
