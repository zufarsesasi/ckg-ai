import { HeartPulse } from "lucide-react";
import { C } from "../theme";

/** Tanda aplikasi: ubin biru membulat dengan ikon HeartPulse, sama dengan components/common/brand-mark.tsx. */
export const BrandMark: React.FC<{ size?: number }> = ({ size = 56 }) => (
  <div style={{ width: size, height: size, flex: "none", borderRadius: size * 0.29, background: C.primary, display: "grid", placeItems: "center" }}>
    <HeartPulse size={size * 0.5} color="white" strokeWidth={2.25} />
  </div>
);
