export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// basePath the app was built with (next.config.ts owns the default and inlines
// it). Needed only for raw URLs that bypass next/link / next/router, e.g.
// window.location.assign.
export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
