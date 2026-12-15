import { z } from "zod";

export type Page<T> = {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
};

export const PageSchema = <T extends z.ZodTypeAny>(item: T) =>
  z.object({
    items: z.array(item),
    total: z.number(),
    page: z.number(),
    size: z.number(),
    pages: z.number(),
  });

// Auth
export const TokenResponse = z.object({
  access_token: z.string(),
  token_type: z.string(),
});

export const AdminOut = z.object({
  id: z.string().uuid(),
  email: z.string().email(),
  full_name: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Admin = z.infer<typeof AdminOut>;

// Puskesmas staff account (role "user"): bound to exactly one puskesmas.
export const UserMeOut = z.object({
  id: z.string().uuid(),
  email: z.string().email(),
  full_name: z.string(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});

// Puskesmas
export const PuskesmasOut = z.object({
  id: z.string().uuid(),
  name: z.string(),
  epus_url: z.string().nullable(),
  asik_url: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Puskesmas = z.infer<typeof PuskesmasOut>;

export const PuskesmasDetailOut = PuskesmasOut.extend({
  is_epus_cred_set: z.boolean(),
  is_asik_cred_set: z.boolean(),
});
export type PuskesmasDetail = z.infer<typeof PuskesmasDetailOut>;

// User
export const UserOut = z.object({
  id: z.string().uuid(),
  email: z.string().email(),
  full_name: z.string(),
  puskesmas_id: z.string().uuid(),
  puskesmas_name: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type User = z.infer<typeof UserOut>;
