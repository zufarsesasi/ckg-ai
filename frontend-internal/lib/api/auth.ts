import { http } from "./client";
import { AdminOut, TokenResponse, UserMeOut } from "./types";
import type { AccountKind } from "@/lib/auth/storage";

// One app, three account pools, each with its own login endpoint:
//  - "internal": internal admins (/admin/auth/*) — full management.
//  - "prod":     the prod admin pool (/prod/auth/*) — read-only, every puskesmas.
//  - "user":     puskesmas staff (/auth/*) — read-only, the backend scopes every
//                read to the user's own puskesmas.
// The JWT `typ` claim cannot tell "internal" from "prod" (both are "admin"), so
// the pool chosen at login is stored with the token (see lib/auth/storage).
// The login form asks which pool, instead of trying one then the next: all pools
// share the login rate-limit keys (email + IP), so a fallback would charge a
// failed attempt on every staff login — and a puskesmas shares one IP.
const BASE: Record<AccountKind, string> = {
  internal: "/admin/auth",
  prod: "/prod/auth",
  user: "/auth",
};

export type Me = {
  full_name: string;
  email: string;
  // Only for "user": the one puskesmas the account is bound to.
  puskesmas_name: string | null;
};

export async function login(
  kind: AccountKind,
  input: { email: string; password: string },
) {
  const { data } = await http.post(`${BASE[kind]}/login`, input);
  return TokenResponse.parse(data);
}

export async function getMe(kind: AccountKind): Promise<Me> {
  const { data } = await http.get(`${BASE[kind]}/me`);
  if (kind === "user") {
    const u = UserMeOut.parse(data);
    return { full_name: u.full_name, email: u.email, puskesmas_name: u.puskesmas_name };
  }
  const a = AdminOut.parse(data);
  return { full_name: a.full_name, email: a.email, puskesmas_name: null };
}

// Server-side revocation: denylists the presented token so it can't be reused
// after logout (the JWT is otherwise valid until its 24h exp). Best-effort —
// the caller clears local state regardless of the outcome.
export async function logout(kind: AccountKind): Promise<void> {
  await http.post(`${BASE[kind]}/logout`);
}
