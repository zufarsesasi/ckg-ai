# frontend-internal

The one CKG frontend (internal admin, Pemantau, puskesmas staff): a Vite +
React + React Router SPA. Conventions live in the repo-root `CLAUDE.md` (§7).

```bash
pnpm install
pnpm dev          # http://localhost:3000/admin/
pnpm typecheck && pnpm lint && pnpm build   # build output: dist/
```

Build-time env (all optional): `VITE_API_URL` (default `http://localhost:8000`),
`VITE_BASE_PATH` (default `/admin`, no trailing slash), `VITE_SIMPUS_URL`
(default `/`).

Production: `Dockerfile` builds `dist/` and serves it with nginx on :3000
(`nginx/default.conf.template`: SPA fallback, security headers, cache headers).
docker-compose feeds the build args from the root `.env` keys `NEXT_PUBLIC_*`.
