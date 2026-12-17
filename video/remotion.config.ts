import { Config } from "@remotion/cli/config";
Config.setVideoImageFormat("jpeg");
Config.setJpegQuality(95);
Config.setCodec("h264");
Config.setCrf(16);
// node_modules adalah symlink ke sidahub: pakai Chrome headless yang sudah ada di sana, jangan unduh lagi.
Config.setBrowserExecutable(
  "/home/zufar/Documents/sidahub/video/node_modules/.remotion/chrome-headless-shell/158.0.8127.2-remotion-v3/linux64/chrome-headless-shell-linux64/chrome-headless-shell",
);
// Cache webpack akan ditulis ke node_modules/.cache (disk root, nyaris penuh): matikan.
Config.setCachingEnabled(false);
