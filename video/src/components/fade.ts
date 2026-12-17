import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

/** Pegas masuk per jeda (frame) dan pudar keluar di 12 frame terakhir adegan. */
export const useScene = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const s = (delay: number, damping = 200) => spring({ frame: frame - delay, fps, config: { damping } });
  const out = interpolate(frame, [durationInFrames - 12, durationInFrames], [1, 0], { extrapolateLeft: "clamp" });
  return { frame, fps, s, out };
};
