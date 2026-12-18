import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import { API_URL, BASE_PATH, SIMPUS_URL } from "@/lib/env";
import { readAuth, clearAuth, takeExpiredKind } from "@/lib/auth/storage";

export const http = axios.create({
  baseURL: API_URL,
  headers: { "Content-Type": "application/json" },
});

http.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const auth = readAuth();
  if (auth?.token) {
    config.headers.set("Authorization", `Bearer ${auth.token}`);
  }
  return config;
});

http.interceptors.response.use(
  (res) => res,
  (err: AxiosError) => {
    if (err.response?.status === 401) {
      // Read the kind before clearing: puskesmas staff can only sign in from
      // SIMPUS, so send them back there instead of to /login. An expired
      // session is already gone from storage: fall back to its remembered kind.
      const kind = readAuth()?.kind ?? takeExpiredKind();
      clearAuth();
      const path = typeof window !== "undefined" ? window.location.pathname : "";
      // Not on /login (would loop) nor /sso (a failed SSO exchange shows its own error).
      if (
        typeof window !== "undefined" &&
        !path.startsWith(`${BASE_PATH}/login`) &&
        !path.startsWith(`${BASE_PATH}/sso`)
      ) {
        window.location.assign(kind === "user" ? SIMPUS_URL : `${BASE_PATH}/login`);
      }
    }
    return Promise.reject(err);
  },
);

export type ApiError = {
  status: number;
  message: string;
  messages: string[];
  fieldErrors: Record<string, string>;
};

const FIELD_PREFIX = /^([\w.]+):\s(.+)$/;

export function asApiError(err: unknown): ApiError {
  if (err instanceof AxiosError) {
    const data = err.response?.data as { detail?: unknown } | undefined;
    const detail = data?.detail;
    const raw = typeof detail === "string" ? detail : (err.message || "Request failed");
    const messages = raw.split("; ").filter(Boolean);
    const fieldErrors: Record<string, string> = {};
    for (const m of messages) {
      const match = FIELD_PREFIX.exec(m);
      if (match) fieldErrors[match[1]] = match[2];
    }
    return { status: err.response?.status ?? 0, message: messages.join("\n"), messages, fieldErrors };
  }
  return { status: 0, message: "Unknown error", messages: ["Unknown error"], fieldErrors: {} };
}
