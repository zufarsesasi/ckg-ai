---
name: ckg-deploy
description: >-
  Deploy the latest committed master to the CKG prod server (simpus-app-prd):
  git pull, rebuild ONLY the Docker images whose code changed, let migrations
  auto-run, and verify health. Use when asked to "deploy", "git pull and rebuild
  on prod", "ship to prod", "update the server", or to apply current master to
  simpus-app-prd. NEVER touches the Postgres container or its volume (prod data).
  Detects in-flight scrape / cron / backfill / merge work and CONFIRMS with the
  user (kill vs kill+resume) before disrupting it. Confirms before any env change
  or anything beyond a plain code rebuild.
---

# CKG prod deploy (simpus-app-prd)

Automates "git pull + rebuild" for this project on the prod box. Built from the
manually-validated deploy done 2026-06-13. The app's compose **bakes code into
images** (no code volumes) and the backend container **runs `alembic upgrade
head` on startup**, so a deploy = pull → build changed images → recreate, and
migrations apply themselves when the backend container restarts.

## HARD RULES (do not violate)

1. **Never touch Postgres or Redis.** Do not `build`, `stop`, `rm`, `restart`,
   `down`, or recreate `postgres` / `redis`. Their data volumes (`ckg_pg19_data`,
   `ckg_redis_data`) are prod. Only ever name app services explicitly and use
   `--no-deps` so compose never recreates a dependency. After deploy, confirm
   `postgres` uptime is UNCHANGED (proof it wasn't touched).
2. **A plain code rebuild needs no extra confirmation. Everything else does.**
   STOP and confirm with the user before: changing any `.env`; killing in-flight
   work; a commit that changes `docker-compose*.yml`, any `Dockerfile`,
   `requirements*.txt` / `pyproject.toml` / `package.json` / `*-lock`, adds/renames
   a service, or anything you don't understand.
3. **`.env` is additive-only.** Only ADD keys that the repo template defines but
   the live file lacks. NEVER modify or remove an existing live value. Ignore
   keys compose injects via `environment:` (`DATABASE_URL`, `REDIS_URL`,
   `SCRAPER_SESSIONS_ROOT`) — they are intentionally absent from `.env`.
4. **Detect in-flight work BEFORE stopping anything.** If a scrape / cron run /
   backfill / merge is pending or running, save its state and ASK the user:
   (a) kill it entirely, (b) kill + resume after rebuild, (c) wait for it to
   finish first, or (d) abort. Never silently kill running work.
   **Exception — cron SYNC / CREATE batches drain themselves** (repo CLAUDE.md
   §12.5): stopping `celery_worker` lets them finish the patients in progress
   and hands the rest to the new worker, so a run at step `sync` / `create`
   needs no kill/resume — just expect the stop to take up to a few minutes
   (grace period 15 min). Say so in the inventory instead of asking. A scrape /
   merge / other task is still waited for only up to 15 min, then killed.
   Never shorten the stop (`-t`, `docker kill`) — a killed task is redelivered
   only after 24 h and its cron run blocks that puskesmas' schedule.

## Environment facts (verify with preflight; update here if they drift)

- Host: `ssh simpus-app-prd`, project dir `~/ckg-ai`, branch `master`.
- Remotes: server pulls `origin` = `Juxtalabs/ckg-ai`. (Dev's `akbarakma/ckg-ai`
  is a GitHub *redirect* to the same repo, so a dev push to either lands here.)
- Compose services: `postgres`, `redis`, `backend`, `celery_worker`,
  `celery_beat`, `frontend-internal` (127.0.0.1:3000). There is ONE frontend:
  `frontend-internal` serves all three roles — internal admin and prod admin
  ("Pemantau") via a login-type selector on the login page, puskesmas staff
  only via SIMPUS SSO (`/sso`, see "One-time: SIMPUS SSO" below). (The old `frontend-dashboard` client app on :3001 and
  `frontend-shared/` were removed; their code now lives in
  `frontend-internal/features/`. See "One-time migration" below.)
  - `backend` build → image `ckg-backend:latest`, **also used by `celery_worker`
    and `celery_beat`** (they have no build section). Rebuilding `backend`
    updates the image; the celery services just need recreating to pick it up.
  - **Report caches are COMPUTED IN `celery_worker`, not the API process.**
    Registry / dashboard scans warm via `request_warm` → Celery `report.warm_one`
    (on cache miss) and the nightly `cron.warm_reports` → `scan_hipertensi_registry`
    / GDP / dashboard scans. So a change to ANY report scan/aggregate only takes
    effect once `celery_worker` runs the new image — recreating only `backend`
    leaves warms (and therefore the dashboards) on OLD code. **NEVER skip
    recreating celery for a report change just because it "looks API-only."**
    (Learned the hard way on the 2026-06-22 hipertensi deploy.)
  - `backend` command: `sh -c "alembic upgrade head && uvicorn ... --workers 4"`
    → **migrations run on container start.**
  - `frontend-internal` is a Vite SPA: the image builds static files and
    serves them with nginx on :3000 (config `frontend-internal/nginx/`, rendered
    at build time with the base path + API origin for the CSP; container
    healthcheck `GET /healthz`). Its build needs `NEXT_PUBLIC_API_URL` and
    `NEXT_PUBLIC_BASE_PATH` from the root `.env` — compose keeps those `.env`
    names and passes them as the `VITE_API_URL` / `VITE_BASE_PATH` /
    `VITE_SIMPUS_URL` build args, so the `.env` needs no rename. `NEXT_PUBLIC_BASE_PATH`
    defaults to `/admin` in compose (`${NEXT_PUBLIC_BASE_PATH:-/admin}`), which
    keeps the current prod URLs; it may be absent from the live `.env` — that is
    fine (if preflight lists it as an env gap, adding `NEXT_PUBLIC_BASE_PATH=/admin`
    is the only safe value). **Never change it in a routine deploy** — it is baked
    into the image at build time and moves every frontend URL (see "Base-path
    migration" below). Optional build arg `NEXT_PUBLIC_SIMPUS_URL`
    (`${NEXT_PUBLIC_SIMPUS_URL:-/}`; where staff are sent on 401/logout; `/` =
    SIMPUS root on simpus.app) — absent from the live `.env` is fine.
  - `backend` mounts `./backend/sso` read-only at `/app/sso` and reads the
    SIMPUS SSO public key from `SIMPUS_SSO_PUBLIC_KEY_FILE` (compose-injected).
    The `.pem` is gitignored and lives only on the server; preflight's
    `===SIMPUS SSO KEY===` section shows whether it is there.
- DB container: `ckg-ai-postgres-1`, user/db both `ckg_ai`
  (`docker exec ckg-ai-postgres-1 psql -U ckg_ai -d ckg_ai ...`).
- nginx (host, port 80, `server_name _`) reverse-proxies:
  `/` → `127.0.0.1:3000` (frontend-internal),
  `/api`-style → `127.0.0.1:8000` (backend). (A server block for the former
  dashboard host used to proxy to `:3001`; after the one-time migration below it
  must point at `:3000` or be retired.) Public TLS is upstream (Cloudflare);
  the origin only listens on :80. nginx config is under `/etc/nginx/` (use
  `sudo -n nginx -T` — passwordless sudo works for nginx).
- Admin API for kill/resume: base `http://127.0.0.1:8000`. Login
  `POST /admin/auth/login` `{email,password}` (creds = `ADMIN_EMAIL` /
  `ADMIN_PASSWORD` in `backend/.env`) → `{access_token}`. Use
  `Authorization: Bearer <token>`.

## Procedure

### Step 0 — Preflight (READ-ONLY)
Run the bundled audit on the server:

```
ssh simpus-app-prd 'bash -s' < .claude/skills/ckg-deploy/preflight.sh
```

It prints: current HEAD, incoming commits/files (`HEAD..origin/master`), the
**image rebuild set**, build/deps/compose-change WARNINGs, `.env` gaps (ignoring
compose-injected keys), disk headroom, `nginx -t`, and the **in-flight work
inventory with resume params**. Read it fully before acting.

### Step 1 — Confirm scope
- If preflight shows a `WARN:` (compose/Dockerfile/deps/new-service change) →
  describe it and CONFIRM before continuing (it's not a plain rebuild).
- If `.env` gaps are listed → CONFIRM, then add ONLY the missing keys to the live
  file (copy the example's line/default; for secrets, ask the user for the value
  or leave a clearly-marked placeholder). Never edit existing lines.
- If the in-flight inventory is non-empty → present it (see Step 5) and get the
  user's choice BEFORE building/stopping anything.

### Step 2 — Pull
```
ssh simpus-app-prd 'cd ~/ckg-ai && git pull --ff-only && git rev-parse --short HEAD'
```
Expect a clean fast-forward. If it is NOT ff (diverged / local changes other than
the known untracked `.env.bak*`) → STOP and report; do not force.

### Step 3 — Build only what changed
From the preflight rebuild set:
```
ssh simpus-app-prd 'cd ~/ckg-ai && docker compose build <backend?> <frontend-internal?>'
```
Build failures are safe (running containers untouched). Skip `frontend-internal`
if its dir didn't change. If nothing under `backend/` or `frontend-internal/`
changed (e.g. docs only), no build/recreate is needed — say so and stop.

### Step 4 — Kill in-flight work (ONLY if user approved in Step 1/5)
Get a token; **first GET the backfill to snapshot its exact resume params**, then
cancel. `GET /admin/cron-backfills/{id}` returns `date_from`, `date_to`,
`cursor_date`, `merge_mode`, `source_scope`, `sync_mode`, `mandiri_only` —
capture **all of them** before cancelling
(preflight's range column shows `cursor_date..date_to`, the REMAINING range, not
the original `date_from`; you resume from `cursor_date` anyway, but grab the real
values so the resume POST in Step 7 is exact). Cancelling a **backfill** also
cancels its current cron run + child scrape/merge, so cancel at the backfill
level, not the children.
```
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/admin/auth/login -H 'Content-Type: application/json' \
  -d "{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$ADMIN_PASSWORD\"}" | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
# backfill:   POST /admin/cron-backfills/{id}/cancel
# cron run:   POST /admin/cron-runs/{id}/cancel          (standalone runs only)
# scrape job: POST /scrape/jobs/{id}/cancel              (standalone only)
# merge job:  POST /merge/jobs/{id}/cancel               (standalone only)
```
(Run these `ssh simpus-app-prd '...'` with the creds sourced from
`~/ckg-ai/backend/.env`.) Confirm each target is `cancelled` before proceeding.

### Step 5 — Recreate (the safe sequence)
Stop schedulers/workers first so nothing queries mid-migration:
```
ssh simpus-app-prd 'cd ~/ckg-ai && \
  docker compose stop celery_worker celery_beat && \
  docker compose up -d --no-deps backend && sleep 14 && \
  docker compose logs backend --tail 40 | grep -iE "running upgrade|application startup|error|traceback"'
```
Verify migrations + boot: logs show each `Running upgrade ...` and `Application
startup complete`, no errors. Then:
```
ssh simpus-app-prd 'cd ~/ckg-ai && docker compose exec -T backend alembic current'   # == head
ssh simpus-app-prd 'cd ~/ckg-ai && docker compose up -d --no-deps celery_worker celery_beat <frontend-internal?>'
```
**Always bring `celery_worker`/`celery_beat` back on the new image** — report
scans run there (see Environment facts), so leaving them on the old image serves
old-code dashboards. If in-flight work led the user to pick "don't disrupt
celery" AND the incoming change touches a report scan/aggregate, surface the
tradeoff explicitly: the report change will NOT appear until celery is recreated.
The clean path is the same as a normal kill+resume — cancel the in-flight work
(Step 4), recreate celery, then resume it (Step 7).

### Step 5.5 — ASIK sync runs K browsers in celery_worker now
Since the Phase C sync speedup, a cron SYNC batch runs `ASIK_SYNC_CONCURRENCY`
Chromium processes **at once inside `celery_worker`**, all sharing one ASIK login
(one bootstrap patient logs in per round; the rest are forbidden from logging in).
Two deploy-time consequences:

- **`docker-compose.yml` sets `shm_size: "2gb"` on `celery_worker`.** Chromium
  renderers thrash `/dev/shm` and Docker's 64 MB default kills them under a
  parallel pool — the failure reads like a flaky ASIK ("Target closed"), not an
  OOM. This is a compose-level change, so `docker compose up -d celery_worker`
  **recreates** the container even when the image is unchanged. That is expected.
- **Memory is the real ceiling, not ASIK.** The box is 4 vCPU / 7.9 GB with the
  worker alone at ~2.6 GB during a backfill; each extra Chromium is ~400-600 MB.
  `ASIK_SYNC_CONCURRENCY` defaults to **2** (unset in `.env` → the code default).
  K=3 is verified on the runner side but NOT on this box. To ramp, add the key to
  `~/ckg-ai/backend/.env` — an `.env` change, so **confirm with the user first**
  (HARD RULE 2) — and watch `free -m` plus the `sync_jobs` failure rate through a
  real batch before leaving it raised. Setting `1` restores strictly-sequential
  behaviour and is the instant rollback if the box struggles.

### Step 6 — Health check
```
ssh simpus-app-prd 'cd ~/ckg-ai && docker compose ps --format "{{.Name}}\t{{.Status}}" && \
  curl -so /dev/null -w "backend %{http_code}\n" http://127.0.0.1:8000/ ; \
  curl -so /dev/null -w "internal %{http_code}\n" http://127.0.0.1:3000/admin/login ; \
  A=$(curl -s http://127.0.0.1:3000/admin/ | grep -oE "/admin/assets/[^\"]+\.js" | head -1) ; \
  curl -so /dev/null -w "asset %{http_code} $A\n" "http://127.0.0.1:3000$A" ; \
  curl -sI http://127.0.0.1:3000/admin/login | grep -ci "^content-security-policy" ; \
  docker compose logs celery_worker --tail 20 | grep -iE "ready|error" ; \
  sudo -n nginx -t 2>&1 | tail -1'
```
Healthy = all app containers `Up` (frontend-internal `(healthy)`; `(health: starting)`
for the first ~30 s after a recreate is normal); **`postgres`
uptime UNCHANGED**; backend `/` → 404 (no root route — that's fine, it is
serving); internal `/admin/login` → 200 (the path follows
`NEXT_PUBLIC_BASE_PATH`: `<base_path>/login`; `/admin` is the default); the JS
asset referenced by `index.html` → 200 (the SPA fallback answers 200 for ANY
path, so `/login` alone only proves nginx is up — the asset proves the bundle
is there) and the CSP count is `1`; celery worker `... ready`; `nginx -t` ok.

If a sync backfill was resumed, also check memory headroom once it is actually
syncing (see Step 5.5) — this is the one health signal the container status does
not reveal:
```
ssh simpus-app-prd 'free -m | head -2; docker stats --no-stream --format "{{.Name}} {{.MemUsage}} {{.CPUPerc}}" | grep celery_worker'
```
Available under ~800 MB, or the worker climbing past ~4.5 GB, means drop
`ASIK_SYNC_CONCURRENCY` — do not wait for renderers to start dying.

### Step 6.5 — Rebuild report caches (ONLY if a report scan/aggregate changed)
Report payloads are cached ~30h; existing keys still hold OLD-code output until
cleared, so even with the new image live the dashboards serve stale data. After
`celery_worker` is on the new image, clear + re-warm the affected caches. The
`DELETE .../cache` endpoint deletes the key AND re-enqueues a warm (which now runs
new code in celery):
```
# registry key: hipertensi_registry:dashboard:{puskesmas_id}:{year}
# list live keys (read-only): docker exec ckg-ai-redis-1 redis-cli --scan --pattern 'hipertensi_registry:*'
for pk in <puskesmas_ids>; do
  curl -s -o /dev/null -w "$pk -> %{http_code}\n" -X DELETE \
    "http://127.0.0.1:8000/hipertensi-reports/registry/cache?puskesmas_id=$pk&year=<year>" \
    -H "Authorization: Bearer $TOKEN"; done   # 204 each
```
Each warm runs in `celery_worker` and takes minutes per puskesmas (heavy decrypt).
Verify a fresh payload carries the new fields by grepping the cached value for a
new marker — **counts only; it holds NIK/nama PII, never print the content**:
`docker exec ckg-ai-redis-1 redis-cli --no-raw GET '<key>' | grep -o '<marker>' | wc -l`.
Sibling caches if their scan changed: HT dashboard `hipertensi_report:dashboard:*`
and GD Puasa `gdp_*` keys have their own `DELETE .../dashboard/cache` endpoints.
The nightly `cron.warm_reports` also refreshes all of them with new code, so any
key you don't clear self-heals by the next nightly run.

### Step 7 — Resume killed work (ONLY if user chose "kill + resume")
Resume each saved item with the SAME params, picking up where it left off. For a
**backfill**, the saved `cursor_date` is the NEXT unprocessed date (NULL = not
started → use `date_from`); resume the remaining range with the same `merge_mode`
**AND** `source_scope` **AND** `sync_mode` **AND** `mandiri_only` (all surfaced by
preflight). **Every one of these silently defaults if you omit it, and the resumed
backfill then does the wrong work while still reporting success:**

| omitted | server default | what you silently lose |
|---|---|---|
| `source_scope` | `both` | an `asik_only`/`epus_only`/`none` backfill re-scrapes everything |
| `sync_mode` | `off` | **the ASIK sync step never runs** — the backfill merges and reports success having pushed nothing |
| `merge_mode` | `normal` | a `no_merge` scrape-only backfill starts merging; a `force_remerge` stops re-merging |
| `mandiri_only` | `false` | a Mandiri-only backfill re-reads Nakes + Tatalaksana |

The `sync_mode` case is the nastiest, because it fails **fast and green**: on a
`source_scope=none` sync-only backfill every merge is already a no-op, so a
resume that dropped `sync_mode` blasts through the remaining dates in seconds and
marks itself `success` having synced zero patients.
```
# new backfill = cursor_date(or date_from) .. date_to — carry ALL FOUR saved params
curl -s -X POST http://127.0.0.1:8000/admin/cron-backfills -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"puskesmas_id":"<pk>","date_from":"<cursor_or_date_from>","date_to":"<date_to>","merge_mode":"<saved>","source_scope":"<saved>","sync_mode":"<saved>","mandiri_only":<saved>}'
```
Example (user's): backfill 1..10 killed at cursor=4, scope `asik_only` → resume
`{date_from:"...-04", date_to:"...-10", merge_mode:"...", source_scope:"asik_only", sync_mode:"off", mandiri_only:false}`.
Sync-only backfill (`source_scope=none`, `sync_mode=normal`) killed at
cursor=2026-01-19 → resume
`{date_from:"2026-01-19", date_to:"2026-02-28", merge_mode:"normal", source_scope:"none", sync_mode:"normal", mandiri_only:false}`.
- **Standalone cron run** for one date → resume as a 1-day backfill
  (`date_from=date_to=target_date`, merge_mode from the puskesmas's cron config).
- **Standalone scrape** → `POST /scrape` `{kind, input:{date:<date_filter>}}`.
- **Merge (single patient)** → `POST /merge/patient/{patient_id}`. **Merge (date
  range)** → re-trigger the same date-range merge from the merge-with-ai flow.
Confirm each resume started, then report the new job/backfill ids.

### Step 8 — Report
Summarize: HEAD before→after, images rebuilt, migrations applied (alembic head),
health table, postgres-untouched confirmation, any report caches rebuilt + verified
(Step 6.5), and any work killed + resumed (with new ids).

## One-time migration: frontend-dashboard removed (FIRST deploy after the merge)

The first deploy that pulls the commit deleting `frontend-dashboard/` is NOT a
plain rebuild — the compose file changed (a service was removed), so preflight
shows `WARN: compose/Dockerfile changed`; confirm per HARD RULE 2. Preflight's
`===LEGACY frontend-dashboard===` section shows whether this is still pending.

1. Deploy as normal (rebuild + recreate `frontend-internal`). Health check
   `<base_path>/login` → 200 on :3000; puskesmas staff and Pemantau now log in
   there (login-type selector), same app as internal admins.
2. The old container `ckg-ai-frontend-dashboard-1` is no longer in compose but
   keeps running on the old image. **Ask the user first**, then stop and
   remove THAT container BY NAME only:
   ```
   ssh simpus-app-prd 'docker ps -a --filter name=^ckg-ai-frontend-dashboard-1$'   # confirm it is the only match
   ssh simpus-app-prd 'docker stop ckg-ai-frontend-dashboard-1 && docker rm ckg-ai-frontend-dashboard-1'
   ```
   **Never** `docker compose up --remove-orphans`, `docker compose down`, or any
   `prune` to get rid of it (repo CLAUDE.md §13/§14). Leave its image alone
   unless the user explicitly asks for that one image by name.
3. Once it is stopped, the nginx server block for the former dashboard host
   (→ `127.0.0.1:3001`) will 502. Tell the user it must be **repointed to
   `127.0.0.1:3000`** (users then reach the unified login) **or retired** — and
   let them choose. nginx config lives on the server under `/etc/nginx/`
   (`sudo -n nginx -T | grep -n 3001` finds it). Any edit is a confirm-first
   change: show the diff, `sudo -n nginx -t`, then reload only on approval.

## One-time: frontend Next.js → Vite (FIRST deploy after the migration)

The commit that moves `frontend-internal` from Next.js to Vite + React Router
changes the Dockerfile and compose, so preflight shows `WARN: compose/Dockerfile
changed` and `WARN: node deps changed` — confirm per HARD RULE 2. It is still a
plain rebuild + recreate of `frontend-internal` only:
- **No `.env` change.** Compose still reads `NEXT_PUBLIC_*` and maps them to the
  new `VITE_*` build args.
- Same port (127.0.0.1:3000), same base path, so the host nginx needs no change.
  The container is now nginx (not `node server.js`); it answers 404 outside the
  base path, as before.
- Health check as in Step 6, including the asset + CSP lines. If the asset is
  404 or the page is blank in a browser, roll back by rebuilding the previous
  commit's `frontend-internal` — the backend is untouched by this change.

## One-time: SIMPUS SSO (FIRST deploy after the SSO change)

The first deploy that pulls migration `0043_simpus_sso` changes how puskesmas
staff sign in: **only via SIMPUS** (SIDAK-FE menu "CKG Bot" → SIDAK-BE
`POST ckgbot/launch` → `<base>/sso` → `POST /auth/simpus-sso`); `POST
/auth/login` for staff now returns 403. Compose and the frontend Dockerfiles
changed, so preflight shows `WARN: compose/Dockerfile changed` — confirm per HARD
RULE 2. Every item below is confirm-first; walk the user through them before
recreating anything:

1. **Tell the user existing local staff accounts stop working** (password
   login is gone; those rows are dead until the same person signs in via
   SIMPUS, which creates a new SSO-linked row).
2. Migration `0043` auto-runs on backend start (Step 5); nothing manual.
3. **Public key on the server**: `~/ckg-ai/backend/sso/simpus_sso_public.pem`
   — the public half of the SIDAK-BE key pair for THIS environment. Generate a
   prod pair; **never reuse the dev pair**. Get the file from the user (it is a
   public key, but still ask). Without it SSO answers 503 and nothing else
   breaks. The key is cached per process — placing/rotating it after the
   backend is up needs a backend restart (`docker compose restart backend`,
   confirm first).
4. **SIDAK side must ship too** (outside this repo — tell the user, do not
   deploy it yourself): SIDAK-BE with `ckgbot.php` + `CkgSsoToken.php` +
   `application/config/ckg_sso.php` + the private `ckg_sso_private.pem` and the
   updated `ckgpull.php` (returns `id_puskesmas`); SIDAK-FE with the "CKG Bot"
   menu. The private `.pem` must be readable by SIMPUS's PHP-FPM user
   (e.g. `chown root:www-data` + `chmod 640`) — an unreadable key makes
   `ckgbot/launch` answer 503 "CKG Bot belum dikonfigurasi" (hit locally
   2026-12-15: key was 600, FPM runs as www-data).
   On the SIMPUS servers (deployed by `simpus-app/deploy.sh`, a fresh `git clone`
   per release) these gitignored files live once in `${APP_SHARED_DIR}/ckg/`
   (`ckg_sso.php`, `ckg_sso_private.pem`, `ckg_pull_users.php`) and are mounted
   read-only by SIDAK-BE's `docker-compose.{production,staging}.yml`; `deploy.sh`
   refuses to deploy if one is missing and test-reads the key as `www-data`. Order does not matter for safety, but staff cannot sign in until both
   sides are live.
5. **SIMPUS pull v2 (one service credential).** `ckg_pull_users.php` on the
   SIMPUS server is `['username' => 'ckg-ai', 'auth_token' => …, 'puskesmas' =>
   [id_puskesmas, …]]` (token: `openssl rand -hex 32`). The
   same username/token plus the SIMPUS API base go into ckg-ai `backend/.env` as
   **new** keys `SIMPUS_API_URL`, `SIMPUS_PULL_USERNAME`, `SIMPUS_PULL_TOKEN`
   (add-only, HARD RULE 3 — ask the user for the values; never echo the token).
   Recreate `backend`, `celery_worker` and `celery_beat` so all three read them.
   Before staff first open CKG Bot, **link** any puskesmas that already exists
   in ckg-ai (puskesmas form → "ID Puskesmas SIMPUS"); otherwise the first SSO
   creates a duplicate empty row. Check read-only:
   `docker exec ckg-ai-postgres-1 psql -U ckg_ai -d ckg_ai -c "SELECT name, simpus_puskesmas_id FROM puskesmas WHERE deleted_at IS NULL ORDER BY name"`.
6. `NEXT_PUBLIC_SIMPUS_URL` is a new optional build arg (default `/`). Add it to
   the root `.env` only if the user wants a non-default value — additive only
   (HARD RULE 3); never edit existing values.

Health check addition: `curl -s -o /dev/null -w "sso %{http_code}\n" -X POST
http://127.0.0.1:8000/auth/simpus-sso -H 'Content-Type: application/json' -d
'{"token":"x"}'` → **401** (key loaded, token rejected). **503** = key missing
or unreadable.

## One-time: local ASIK captcha solver (FIRST deploy after the change)

ASIK login captcha is now read locally (`scrapers/asik/captcha_local.py`): an
SVM from `captcha-solver/`, ddddocr two-model agreement when the SVM file is
unusable. No LLM (`ASIK_CAPTCHA_SOLVER=llm` in `backend/.env` restores the old
path — an `.env` change, confirm first). Preflight shows a `pyproject.toml` and
compose change — confirm per HARD RULE 2. Confirm-first, in this order:

1. **Disk first** (`df -h /`): the image grows by several hundred MB
   (scikit-learn, scikit-image, scipy, onnxruntime, opencv) plus the 127 MB
   model. Low space is a stop-and-ask (§13), not a cleanup.
2. **The pip layer rebuilds, and so does the Chromium layer after it**
   (`playwright install --with-deps chromium`, ~1.2 GB from
   storage.googleapis.com — see the backend Dockerfile header). If the box
   cannot resolve that host, the build fails; report it, do not work around it.
3. **Copy the model** (not in git, >100 MB) from the user's machine to
   `~/ckg-ai/captcha-solver/models/model_1000.pkl` (ask the user for the file;
   `scp` it). `celery_worker` mounts `./captcha-solver/models` read-only at
   `/app/captcha-solver/models`. Without it logins still work via ddddocr
   (more captcha refreshes) and the scrape log says `CAPTCHA_LOCAL: SVM tidak
   dipakai (...)`.
4. After recreating `celery_worker`, check the model loads with the image's
   scikit-learn (prints `OK` or the reason it is refused):
   `docker compose exec celery_worker python -c "import sys; sys.path.insert(0,'/app/scrapers/asik'); import captcha_local as L; m,r=L.load_svm('/app/captcha-solver/models/model_1000.pkl'); print('OK' if m else r)"`

A retrained model with another file name → set `ASIK_CAPTCHA_MODEL_PATH`
(add-only `.env` key, confirm first). Bumping scikit-learn in `pyproject.toml`
means retraining: an old pickle is refused (→ ddddocr fallback), never used.

## Base-path migration (separate, confirm-first — NOT part of a normal deploy)

Planned future target: serve the app at `https://simpus.app/ckg-bot` instead of
`/admin`. That is its own change, done only on the user's explicit go:
- set `NEXT_PUBLIC_BASE_PATH=/ckg-bot` in the root `.env` (an `.env` change —
  confirm) and rebuild `frontend-internal` (the value is baked at build time
  into both the bundle and the container's nginx config; compose passes it as
  `VITE_BASE_PATH`);
- nginx must proxy `/ckg-bot/` → `127.0.0.1:3000` **keeping** the prefix, and the
  API (e.g. `/ckg-bot/api/`) → `127.0.0.1:8000` **stripping** it;
  `NEXT_PUBLIC_API_URL` must match the new API path;
- `TRUSTED_PROXY_COUNT` in `backend/.env` must be recounted for the extra proxy
  hop (wrong count = wrong client IPs for rate-limit / audit).

## Notes
- gpt-oss LLM outages: with the fail-loud merge fix live, cron `merge` steps FAIL
  (and halt their backfill) while the provider is down — that's intended. To keep
  scraping cleanly meanwhile, set the cron config / backfill to **`no_merge`**
  mode; re-merge later (`backend/scripts/find_silent_merge_failures.py` lists what
  to re-merge).
- `docker compose` (v2) on this host. If a command errors with "no configuration
  file", ensure `cd ~/ckg-ai` first.
- The SSH banner prints a legal warning before output — ignore it / filter with
  `grep -vE '^=+$|WARNING|Unauthorized|Helpdesk|Kementerian'`.
