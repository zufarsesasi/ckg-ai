import { fileURLToPath, URL } from "node:url";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// Build-time URL prefix (no trailing slash). Assets are served under
// `${basePath}/assets/…`; lib/env.ts derives BASE_PATH (router basename) from
// import.meta.env.BASE_URL, so this is the one default.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const basePath = process.env.VITE_BASE_PATH ?? env.VITE_BASE_PATH ?? "/admin";

  return {
    base: `${basePath}/`,
    plugins: [react()],
    resolve: {
      alias: { "@": fileURLToPath(new URL(".", import.meta.url)) },
    },
    server: { port: 3000, strictPort: true },
    build: { outDir: "dist" },
  };
});
