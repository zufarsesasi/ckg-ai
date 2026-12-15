export const API_URL =
  import.meta.env.VITE_API_URL ?? "http://localhost:8000";

// Base path the app was built with (vite.config.ts owns the default via
// `base`; BASE_URL is that value with a trailing slash). Used as the router
// basename and for raw URLs that bypass the router, e.g. window.location.assign.
export const BASE_PATH = import.meta.env.BASE_URL.replace(/\/$/, "");

// Where puskesmas staff ("user" kind) sign in: they only log in via SIMPUS's
// "CKG Bot" menu, so on 401 / logout they go back there, not to /login.
// On simpus.app, "/" is SIMPUS itself; set VITE_SIMPUS_URL for local dev.
export const SIMPUS_URL = import.meta.env.VITE_SIMPUS_URL ?? "/";
