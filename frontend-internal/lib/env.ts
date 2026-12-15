export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// basePath the app was built with (next.config.ts owns the default and inlines
// it). Needed only for raw URLs that bypass next/link / next/router, e.g.
// window.location.assign.
export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

// Where puskesmas staff ("user" kind) sign in: they only log in via SIMPUS's
// "CKG Bot" menu, so on 401 / logout they go back there, not to /login.
// On simpus.app, "/" is SIMPUS itself; set NEXT_PUBLIC_SIMPUS_URL for local dev.
export const SIMPUS_URL = process.env.NEXT_PUBLIC_SIMPUS_URL ?? "/";
