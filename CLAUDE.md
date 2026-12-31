# CLAUDE.md

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

**This file is the contract for every machine and every agent working on this
repo.** More than one person works here, each with their own assistant, their own
settings, and their own habits — none of which travel. Only what is committed
here does. So a convention that lives in someone's head, in a chat, or in a
machine-local config **does not exist** as far as the next contributor's agent is
concerned: it will reason from the code in front of it, reach a different and
locally-reasonable conclusion, and ship it. If you learn something that should
constrain the next change — a workflow, a trap, an invariant, an incident —
**write it here, in the same PR**. Rules §11–§14 exist because each of them was
learned the expensive way.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

## 5. SQLAlchemy Query Discipline

**Never SELECT *. Load only columns the endpoint actually returns.**

- Always use `load_only(Model.col1, Model.col2, ...)` on every ORM query.
- For joined relationships, chain `.load_only(...)` on the `joinedload(...)` option too.
- Some model columns are heavy blobs (e.g. `Puskesmas.epus_cred`, `Puskesmas.asik_cred`). Loading them when not needed wastes memory and bandwidth.
- Each endpoint/handler owns its query. Don't rely on a dependency that loaded a "full" ORM object and then access extra fields — the dep can't know what you need.
- For auth-gating only (no data needed), use deps that return just the UUID (`get_current_user_id`, `get_current_admin_id`) and write your own targeted query in the handler.

Pattern for a handler that joins a relationship:
```python
obj = db.scalar(
    select(Model)
    .options(
        load_only(Model.id, Model.field_a, Model.field_b),
        joinedload(Model.relation).load_only(Related.name),
    )
    .where(Model.id == some_id)
)
```

### 5.1 `contains_eager` when you need INNER JOIN + eager-load

When the query needs an explicit `.join(Model.relation)` (e.g. to gate on the parent — soft-delete guard via the auto-filter on the related table — or to filter against related columns) AND wants to eager-load that same relation, use `contains_eager`, NOT `joinedload`.

`joinedload(Model.rel)` emits a SECOND, separately-aliased LEFT OUTER JOIN. Combined with an explicit `.join(Model.rel)` you end up with two joins to the same table — wasteful and confusing.

`contains_eager(Model.rel)` attaches the eager-load to the explicit `.join(...)` — one join, used for both filtering and population.

Pattern (job-list with soft-delete-of-puskesmas guard):
```python
stmt = (
    select(Job)
    .join(Job.puskesmas)  # INNER JOIN — auto soft-delete filter on Puskesmas excludes orphans
    .options(
        load_only(*_JOB_OUT_COLS),
        contains_eager(Job.puskesmas).load_only(Puskesmas.name),
    )
    .order_by(Job.created_at.desc())
)
```

Use plain `joinedload(...)` only when you do NOT need an explicit join (e.g. LEFT OUTER eager-load where the relation may legitimately be missing and you want NULLs preserved).

For pure log/stream/exists-style endpoints that only need a column from the parent for a soft-delete check (no eager-load required), the bare `.join(Model.rel)` with no `contains_eager` / `joinedload` is correct and intentional. Match this pattern across sibling endpoints of the same resource — don't mix.

## 6. Soft-Delete Query Filtering

A global SQLAlchemy event listener in `backend/app/core/soft_delete.py` auto-injects `deleted_at IS NULL` into every SELECT that touches a `SoftDeleteMixin` model (`User`, `Admin`, `Patient`, `Puskesmas`, `LlmConfig`, `ScrapeJob`).

- **SELECTs**: filter is automatic — do not repeat it.
- **UPDATEs / DELETEs / raw SQL**: auto-filter does NOT apply — add `Model.deleted_at.is_(None)` to `.where(...)` explicitly.
- **Bypass**: use `.execution_options(include_deleted=True)` only when soft-deleted rows are intentionally wanted.

## 7. Frontend Conventions (Vite + React Router + TanStack Query)

Stack: Vite + React Router (client-only SPA, routes in `src/router.tsx`) + TypeScript + Tailwind v4 + TanStack Query v5 + zod + react-hook-form. Lives in `/frontend-internal`.

### 7.1 Cache-update over refetch
Mutations MUST update the TanStack Query cache directly in `onSuccess`. Do NOT call `invalidateQueries` or `refetch` to "just refresh the list" after a CRUD mutation. Allowed exceptions:
- The mutation has side-effects on unrelated queries the server computes (justify in a comment).
- A terminal SSE event arrives (e.g. scrape `done`) and the server holds derived totals — invalidate exactly the affected detail key, once.
- The user explicitly asks to refresh.

Pattern:
```ts
onSuccess: (created) => {
  qc.setQueryData(keys.detail(created.id), created);
  qc.setQueriesData<Page<T>>({ queryKey: keys.all }, (old) =>
    old ? { ...old, items: [created, ...old.items], total: old.total + 1 } : old);
}
```

### 7.2 Lazy data fetching
- Queries live inside the page component that needs them — never in `(dashboard)/layout.tsx` or above.
- The dashboard layout fires only the `me` endpoint of the session's pool (`useMe()`, cached `staleTime: Infinity`).
- Sidebar `<Link>`s never prefetch (React Router's default; don't add `prefetch`) — navigation is the only fetch trigger.
- For lists rendered on demand (form selects, etc.), pass `enabled` to gate the query on the open state.
- No polling. Status comes from SSE; one final invalidate on terminal event.

### 7.3 Query-key factory per resource
Every `lib/hooks/use-<resource>.ts` exports a `<resource>Keys` object. Never inline string-array keys at call sites.

### 7.4 Pagination
List queries take `{ page, size }` in their key and use `placeholderData: keepPreviousData`. Reset `page = 1` whenever a filter input changes.

### 7.5 Forms
react-hook-form + zod resolver. Schemas live in `lib/api/types.ts` next to the API type so one definition drives both runtime validation and TypeScript inference (`z.infer<typeof X>`). Reset form on dialog open via `useEffect`, not on render.

### 7.6 Auth & API client
- JWT stored in `localStorage["ckg.auth"]` as `{ token, exp, kind }` (see §7.15). Read via `useAuth()` from the zustand store hydrated by `useAuthHydration()` in the providers.
- Single axios instance in `lib/api/client.ts` attaches `Authorization: Bearer <token>`. On 401 it clears auth and redirects to `/login` (kind `"user"`: to `SIMPUS_URL`, §7.15). An expired session is deleted on read, so `readAuth()` first stores its kind in `localStorage["ckg.auth.expiredKind"]`; the interceptor, `RequireAuth` and the root page use `readAuth()?.kind ?? takeExpiredKind()` — otherwise an expired petugas lands on `/login` (bug fixed 2026-12-17). `writeAuth` clears it.
- Per-resource API modules in `lib/api/*.ts` parse responses through zod. Never call `axios` directly from a component.

### 7.7 Error responses (one shape, many messages)

Backend contract: every non-2xx response body is `{"detail": "<string>"}`. Multiple errors are joined with `"; "` (the backend's 422 handler in `backend/app/main.py` enforces this for Pydantic errors). Field-validation messages are prefixed with the field path, e.g. `"email: value is not a valid email; password: too short"`.

Frontend rules:
- Always parse errors via `asApiError(err)` from `lib/api/client.ts`. Returns `{ status, message, messages, fieldErrors }`. Never read `error.response.data` directly.
- For toast display, pass `asApiError(err).message` — it is newline-joined and renders multi-line in sonner.
- For forms, do **not** call `toast.error` in the `catch` block. Use `applyApiErrorToForm(err, form.setError, KNOWN_FIELDS)` from `lib/api/form-errors.ts`. It maps prefixed messages → `setError` per field and toasts any leftover non-field messages. `KNOWN_FIELDS` is a `readonly` tuple of the schema's paths.
- For inline rendering (page-level error states), use `<ErrorState error={...} />` — it renders a bulleted list for multiple messages and a single line for one.
- Never iterate `toast.error(...)` per message. One error event = one toast.
- Backend rule: never raise `HTTPException(detail=[...])` or `HTTPException(detail={...})`. If multiple business errors must surface, join with `"; "`.

### 7.8 SSE
Use the native `EventSource` with `?token=<JWT>` query param (the backend reads token from query for SSE compatibility). Always `close()` on unmount. On `done`/`failed`/`cancelled` events: close the stream and `qc.invalidateQueries({ queryKey: scrapeKeys.detail(jobId) })` exactly once to refresh server-computed totals.

### 7.9 Performance rules (Vercel React best-practices)
- No barrel imports (`bundle-barrel-imports`) — import directly from the file.
- `React.lazy` + `<Suspense>` for heavy charts and rarely-rendered widgets (`bundle-dynamic-imports`); see `app/(dashboard)/llm-logs/page.tsx` for `UsageChart`. Pages are code-split per route via `lazy` in `src/router.tsx`.
- Stable query keys via the factory; memoize the query object with `useMemo` when it depends on multiple inputs.
- Functional `setState` (`rerender-functional-setstate`).
- No components defined inside other components (`rerender-no-inline-components`).
- Don't subscribe to state only used in callbacks (`rerender-defer-reads`) — read from the zustand store with a selector.

### 7.10 File layout
- `app/` — page components (the folder names mirror the URLs); `src/router.tsx` is the one route table that maps paths to them. Pages stay thin and compose components.
- `components/ui/` — primitive UI (buttons, inputs, dialogs).
- `components/<domain>/` — domain-specific composites (e.g. `puskesmas/`, `scrape/`).
- `components/common/` — cross-cutting: `PageHeader`, `Pagination`, `ConfirmDialog`, `EmptyState`, `ErrorState`.
- `lib/api/` — transport (one module per resource).
- `lib/hooks/` — TanStack Query hooks (one module per resource).
- `lib/` — pure utilities (env, cn, auth storage).

### 7.11 What NOT to do
- Don't add a global `<Toaster />` per page; it's already mounted once in `app/providers.tsx`.
- Don't put TanStack Query hooks behind another wrapper hook unless reuse is real.
- There is no frontend server: the build is static files served by nginx (`frontend-internal/nginx/`). Every API call goes from the browser to the CORS-allowlisted FastAPI on :8000 — don't add an SSR / Node server or a proxy layer.
- Don't read tokens from cookies — backend expects `Authorization` header (or `?token=` for SSE).

### 7.12 List filter state in zustand (no URL params)
List pages that link to a detail page MUST keep their filter/search/pagination state in a per-resource zustand store under `lib/stores/<resource>-list-store.ts`, NOT in `useState`.

Why: `useState` dies when the list component unmounts on detail navigation, so the in-page Back button (and browser back) land on a fresh list with all filters reset. A zustand store outlives the unmount, and TanStack Query cache-hits on the same factory key — instant restore, no extra fetch.

Why not URL params: this app intentionally keeps the SPA feel — no `?page=` / `?name=` in the address bar.

Rules:
- One store per resource: `usePuskesmasListStore`, `useScrapeJobsListStore`, etc. File: `lib/stores/<resource>-list-store.ts`.
- Store shape: one field per filter + `setX()` per field + `reset()`. Any setter that changes a filter MUST reset `page` to 1.
- In-memory only — no `persist` middleware. Hard reload resets to defaults.
- Read via individual selectors (`s.page`, `s.name`, …) — don't subscribe to the whole store object.
- Truly local UI state (open/close dialog, "editing" row) stays in `useState`. Only navigation-relevant state belongs in the store.
- Detail-page Back link stays a plain `<Link href="/<resource>">` — no `router.back()`, no `from` query param.
- Lists without a detail route (`users`, `llm-configs`, `llm-logs`) may keep `useState` until they add one.

### 7.13 Debounce text-search filters

Free-text inputs that feed a TanStack Query key MUST be debounced before entering the key. Use `useDebouncedValue` from `lib/hooks/use-debounced-value.ts` with the default 300 ms delay. The raw value still drives the `<Input>` (and the zustand list store, per 7.12) so typing feels instant; only the query input is debounced.

Pattern:
```ts
const name = usePuskesmasListStore((s) => s.name);
const debouncedName = useDebouncedValue(name);
const query = useMemo(
  () => ({ page, size: 20, name: debouncedName.trim() || undefined }),
  [page, debouncedName],
);
```

Does NOT apply to:
- `<Select>`, checkbox, date picker — single deliberate commit, no per-keystroke firing.
- Inputs that filter client-side only (no API round-trip).

If a screen needs a different delay, pass it explicitly (`useDebouncedValue(value, 500)`) and add a one-line comment explaining why.

### 7.14 API-backed dropdowns

Any picker whose options come from a paginated API MUST use `components/ui/async-combobox.tsx`. Required behaviors: (1) fixed max-height with a scrollable list region so long results never overflow the viewport; (2) infinite scroll via `useInfiniteQuery` + IntersectionObserver sentinel that calls `fetchNextPage` when the bottom comes into view; (3) debounced search input (`useDebouncedValue`) that drives the server-side `name`-style filter.

Static-option dropdowns (fixed enums, day/month) keep using `<Select>`.

Define a resource adapter hook following this signature:
```ts
function useFooOptions(search: string): {
  options: { id: string; label: string }[];
  isLoading: boolean;
  isFetchingNextPage: boolean;
  hasNextPage: boolean;
  fetchNextPage: () => void;
  error: unknown;
}
```

Use a separate `infiniteList` key namespace in the query-key factory (e.g. `fooKeys.infiniteList(q)`) so that existing `setQueriesData` mutation patches against `fooKeys.lists()` do not collide with `InfiniteData<Page<T>>` shape. Update each mutation's `onSuccess` to also patch `infiniteLists()`.

When a selected id may not be in the loaded pages (edit forms, persisted filters), pass `selectedLabel` from the resource's detail-cache so the trigger renders the correct name immediately:

```tsx
<AsyncCombobox
  value={value}
  onChange={onChange}
  useOptions={useFooOptions}
  selectedLabel={detailQuery.data?.name}
  placeholder="Select…"
/>
```

### 7.15 Roles in the one app

One app, three login pools. The login page has a role selector with only
**Pemantau** and **Admin** — no fallback chain across pools, because the password
pools share one login rate-limit key (email+IP). Puskesmas staff never use the
login page (see "Petugas sign in only via SIMPUS" below).

| Role | Pool | Can do |
|---|---|---|
| `internal` admin | `/admin/auth/*` | full management; lands on `/dashboard` |
| `prod` admin ("Pemantau") | `/prod/auth/*` | read-only, all puskesmas |
| `user` ("Petugas Puskesmas") | `POST /auth/simpus-sso` only | read-only, own puskesmas only (backend scopes every read) — three write exceptions, below |

- JWT `typ` cannot tell internal from prod (both `"admin"`), so
  `lib/auth/storage.ts` stores `kind` alongside the token. A stored session
  without `kind` = logged out.
- `canOpen(kind, pathname)` in `lib/auth/roles.ts` is the **one** list of routes
  read-only roles may open (`/patients`, `/merge-conflicts`, the `/sync-jobs`
  list — not `/sync-jobs/[id]`). It drives both the sidebar and
  `components/auth/role-guard.tsx` (redirects to `homeFor(kind)`). New page for
  read-only roles → add it there, nowhere else.
- `useIsAdmin()` (`lib/hooks/use-is-admin.ts`) = sees all puskesmas
  (internal | prod); drives puskesmas filters. `useCanManage()` = internal only;
  gate **every** action button (scrape / merge / sync / ASIK create / manage) on it.
- UI gating is cosmetic; the backend is the real guard. Action endpoints use
  `get_internal_admin_principal`. Read endpoints a user may hit use
  `get_principal` / `get_dashboard_principal` and scope to own puskesmas.
  `tests/test_security_hardening.py` pins `_EXPECTED_PROD_SURFACE`,
  `_EXPECTED_USER_SURFACE` and `test_action_endpoints_require_internal_admin` —
  a new endpoint reachable by prod/user must be added there deliberately.
- **The THREE petugas writes** (all decided 2026-12-15), always for their **own**
  puskesmas (`routes/me.py`, `get_current_user_id`; puskesmas from the user row,
  never the URL; admin tokens → 403):
  1. ASIK credential — set / replace / clear, **write-only, never view**:
     `GET|PUT|DELETE /me/puskesmas/asik-credential`. Responses are
     `AsikCredStatus` (has_credential, audit, breaker), never the credential.
  2. Daily schedule ("Jadwal Otomatis") in plain language:
     `GET|PUT /me/puskesmas/jadwal` — on/off, time, "isi ASIK otomatis"
     (sync), "daftarkan pasien baru" (create_new, only with sync). It edits the
     puskesmas' one `CronConfig` and never downgrades admin-only knobs
     (merge mode, lookback, offset, FORCE_RESYNC); backfills / run-now / delete
     stay internal-admin. GET also reports prerequisites (ASIK credential,
     breaker pause, default alamat) and `proses_terakhir`: the outcome of the
     latest **scheduled** backfill (`cron_config_id` = this config; admin
     backfills / run-now ignored) — status, failed step as an Indonesian label,
     and a sentence mapped by `sync_failure_reason.cron_failure_reason`, **never
     the raw `error_message`**. Two queries at most (backfill, then the failed
     run's step only when failed).
  3. Default ASIK domicile for new-patient registration ("Alamat default
     pasien baru"): `GET|PUT /me/puskesmas/alamat-default` (all 4 levels
     required; audit `asik_alamat_updated_at/_by`). GET returns `saran`, the
     puskesmas' SIMPUS region resolved live to ASIK's own list, while no alamat
     is set. For the picker, `GET /asik-locations/{level}` (public ASIK data)
     is open to user tokens too.
  **The ONE petugas-triggered ASIK action: "Cek kredensial"** (decided
  2026-12-17, `app/services/asik_cred_check.py`, task `asik_cred.check`):
  `POST /me/puskesmas/asik-credential/check` + SSE
  `GET …/check/stream?token=`. One login-only run (`scraper.py --login-only`:
  a FRESH login in a new context, session saved on success, no navigation, no
  scraping), own puskesmas only. Refused (409) without a credential, while
  ASIK login is paused, while a check runs, and while that puskesmas has ASIK
  work pending/running (ASIK `ScrapeJob`, any `SyncJob` incl. create, or a
  `CronRun` at an ASIK/SYNC/CREATE step — a fresh login would end that job's
  ASIK session; one batched EXISTS query); **rate-limited** to 1 per 5 min per
  puskesmas (Redis `SET NX EX 300` → 429, taken last so refusals don't burn
  it). The slot deliberately survives a credential change (ASIK locks the
  account after 5 rejected submits); the 429 says so. 120 s wall clock. **Never
  automatic** — saving a credential never logs into ASIK (tutorial recordings
  save on camera). It **does not trip the breaker**: wrong / failed verdicts
  never count, `ok` only resets the counter (never lifts a pause). Verdict
  (`running | ok | wrong_credentials | failed`) lives in Redis 1 day, exposed as
  `AsikCredStatus.last_check`; every credential set/clear drops it. "Failed"
  (captcha / network / no solver / timeout) never says the credential is wrong.
  Test it only against the fake ASIK (`scrapers/asik/tests/fake_asik.py`).
  Everything else stays forbidden for petugas: no SIMPUS/ePus credential, no
  scrape, no sync, no create, no run-now, no backfill. Pinned by
  `_USER_WRITE_EXCEPTIONS` and `_USER_ENQUEUES` (exactly which task each
  user-reachable route may enqueue, helpers included) in
  `test_security_hardening.py` — do not add a fourth user write or a second
  petugas-triggered ASIK action without an explicit decision.
- **Alamat auto-fill from SIMPUS** (`app/services/asik_alamat_resolver.py`,
  task `asik_alamat.autofill`): the launch token carries a `wilayah` claim
  (puskesmas prov/kab/kec/kel from SIMPUS `master_puskesmas`), stored in
  `puskesmas.simpus_wilayah`. While the puskesmas has no default alamat, each
  SSO enqueues the task, which matches the region to ASIK's teritorial list
  (provinsi/kota by code, kecamatan/kelurahan by code else normalized name —
  SIMPUS kecamatan may be a 7-digit BPS code) and saves **only a full 4-level
  match, never over an existing value**. A partial match is only offered to
  petugas as `saran`. No ASIK call in the SSO request path, and the resolver
  reads ASIK's lists from the picker's Redis index (`list_locations`, 7-day
  TTL) — never a live search per level (decided 2026-12-17). Only a cold index
  downloads the level once, exactly as the picker does.
- **ASIK login breaker** (`app/services/asik_login_breaker.py`): the scraper's
  login loop prints `ASIK_LOGIN_EXHAUSTED` when it gives up — after 20
  attempts, or **at once** when ASIK's dialog says "Email atau kata sandi Anda
  salah" (retrying can't help and would walk the real account into ASIK's
  lockout: 5 rejected submits → "batas percobaan login … setelah 2 menit",
  HTTP 501, which the loop waits out). `ASIK_LOGIN_MODAL: <text>` is printed
  per rejected submit; wording table in `helpers/auth.py::_classify_login_modal`.
  After a rejected submit the page fetches a fresh captcha **by itself** — the
  loop must not click refresh too (two racing captchas made correct answers
  fail as "kedaluwarsa"; measured live 2026-12-17). Each
  ASIK scrape / sync / create run that printed it bumps
  `puskesmas.asik_login_failures`; at 2 ASIK logins are **paused**
  (`asik_login_paused_at`) — tasks fail with `Login ASIK dijeda: …` without
  launching a browser, `cron.advance` fails ASIK/SYNC/CREATE steps, batches stop
  at the first exhausted login. `cron.advance` likewise fails those steps at
  once, without retries, when the puskesmas has **no ASIK credential** stored
  (`asik credentials not set`, decided 2026-12-17; paused is checked first).
  A successful job resets the counter (not the pause). Every ASIK credential
  set/clear (admin or petugas) writes `asik_cred_updated_at/_by`, clears the
  breaker and deletes that puskesmas' saved ASIK session dir. Internal admin
  can lift a pause without new creds: `POST /puskesmas/{id}/asik-login/resume`.
- **ASIK login captcha is solved locally, no LLM** (decided 2026-12-17;
  `scrapers/asik/captcha_local.py`, backend `_build_captcha_solver`):
  the SVM trained in `captcha-solver/` answers only at confidence ≥ 0.7
  (else refresh, never a guess); when its file is missing / refused, ddddocr
  answers only if its standard + beta models agree on 4 digits. The solver
  reads the ORIGINAL `<img>` data URL, not a screenshot (the model was trained
  on originals). The `.pkl` is **not in git**: copied to the server and
  mounted into `celery_worker` (`ckg-deploy` skill). Its preprocessing must stay
  identical to `captcha-solver/models/seg2.py` and scikit-learn is pinned
  exactly in `pyproject.toml` — both pinned by
  `scrapers/asik/tests/test_captcha_local.py` (outside backend `testpaths`:
  run `cd scrapers/asik && ../../backend/.venv/bin/python -m pytest tests/`).
  A model that loads but fails a one-time self-check (wrong feature count,
  broken OpenCV / scikit-image) is refused like a missing one. No usable solver at all →
  the login fails **without** `ASIK_LOGIN_EXHAUSTED` (an install problem must
  not trip the breaker). `ASIK_CAPTCHA_SOLVER=llm` brings back the
  llm_config path.
- Base path is build-time: `VITE_BASE_PATH` (default `/admin`, set once in
  `vite.config.ts` as Vite `base`; `BASE_PATH` in `lib/env.ts` = router
  `basename`). The image's nginx config is rendered with the same value, so
  serving and bundle can't disagree. Target deploy `https://simpus.app/ckg-bot`
  builds with `/ckg-bot`. Never hardcode `/admin` in client code
  (`window.location` etc.); React Router's `<Link>` / `navigate` apply the
  basename automatically.
- Build env names: the root `.env` / compose keep the old keys
  `NEXT_PUBLIC_API_URL` / `NEXT_PUBLIC_BASE_PATH` / `NEXT_PUBLIC_SIMPUS_URL`;
  `docker-compose.yml` maps them onto the Dockerfile's `VITE_API_URL` /
  `VITE_BASE_PATH` / `VITE_SIMPUS_URL` build args. Code reads only `VITE_*`.
  Don't rename the `.env` keys (prod `.env` is add-only, §13).

**Petugas sign in only via SIMPUS** (`backend/app/core/simpus_sso.py`,
`routes/auth.py`, `frontend-internal/app/sso/page.tsx`):

- Flow: SIDAK-FE menu **"CKG Bot"** (SIMPUS `id_role` 3 only) → SIDAK-BE
  `POST ckgbot/launch` mints a 60 s one-time RS256 token → `<base>/sso#token=…` →
  `/sso` strips the hash, `POST /auth/simpus-sso` → normal `typ="user"` token,
  8 h (`USER_SESSION_TTL_MINUTES`). The backend checks sig/alg/iss/aud/exp,
  role == 3, and `jti` replay (Redis, fails closed), then upserts the `users`
  row by `simpus_user_id`.
- `POST /auth/login` (staff password) returns **403**. A user created with a
  password is a dead account. **Revoke** a staff user = soft-delete its `users`
  row (SSO refuses soft-deleted users; there is no un-delete route).
- **Never** reuse SIMPUS's own JWT / `secret_key` or relay SIMPUS passwords (its
  login response carries PCare/SatuSehat secrets; its JWT is HS256 on
  `secret_key`). Key pair: private in SIDAK-BE
  `application/config/ckg_sso_private.pem` (+ `ckg_sso.php`, both gitignored);
  public in ckg-ai `backend/sso/simpus_sso_public.pem` (gitignored, mounted
  read-only at `/app/sso`, `SIMPUS_SSO_PUBLIC_KEY_FILE`). One pair per
  environment. Missing key → the endpoint answers 503, nothing else breaks. The
  key is cached per process: rotating it needs a backend restart.
- **Which puskesmas take part is decided in SIMPUS**, not here: SIDAK-BE
  `application/config/ckg_pull_users.php` holds ONE service credential for
  ckg-ai (`username`, `auth_token`) and the allowlist `puskesmas` (SIMPUS
  `id_puskesmas` ints). `ckgbot/launch` refuses staff of an unlisted puskesmas
  and adds a `puskesmas_name` claim; `ckgpull/kunjungan?id_puskesmas=N` serves
  only listed ids. ckg-ai holds the same credential in `backend/.env`
  (`SIMPUS_API_URL`, `SIMPUS_PULL_USERNAME`, `SIMPUS_PULL_TOKEN`); the
  per-puskesmas `simpus_api_url` / `simpus_cred` columns are no longer used.
- **Auto-provision** (decided 2026-12-15): the first SSO from a listed
  puskesmas creates its `puskesmas` row (name from the claim,
  `simpus_puskesmas_id` = the key) plus a **disabled** `CronConfig` — nothing
  logs into ASIK until someone switches the schedule on. A soft-deleted
  puskesmas with that id is **revoked**: SSO answers 403 and never recreates it.
  A puskesmas that existed in ckg-ai before must be **linked first** (internal
  admin sets "ID Puskesmas SIMPUS" in the puskesmas form), or its staff's first
  SSO would create a second, empty row. No `puskesmas_name` claim (an old
  SIDAK-BE) → 403 "Puskesmas belum terhubung ke CKG Bot".
- Frontend: kind `"user"` goes to `SIMPUS_URL` (`VITE_SIMPUS_URL`,
  build-time, default `"/"` = SIMPUS root on simpus.app) on 401 and on logout —
  never to `/login`.

### 7.16 Design language (Apple-style minimalist, since 2026-12-15)

Tokens live in `app/globals.css`; primitives in `components/ui/` and
`components/common/` already apply them. Pages compose those — they don't restyle.

- Grey canvas (`--background`), white `Card` surfaces (rounded-2xl, soft shadow,
  **no border**). Group with cards, not bordered/dashed boxes; a nested area is
  `bg-[var(--muted)]/60 rounded-xl`. Tables sit directly in `<Card className="overflow-hidden">`.
- One accent, `--primary` (Apple blue). Status uses the semantic tokens
  `--success / --warning / --destructive / --info` (+ `*-soft` fills) via
  `Badge` variants or the banner pattern (`rounded-xl bg-[var(--warning-soft)] px-4 py-3`
  + icon in `--warning`). **Never** raw Tailwind palette colours (`bg-green-100`,
  `text-red-700`, …) or hex in components — they break dark mode and drift.
- System font stack; titles via `PageHeader` (28px); section titles `CardTitle`;
  secondary text `text-[13px] text-[var(--muted-foreground)]`; IDs/NIK `font-mono`,
  numbers `tabular-nums`.
- No gradients, glow, emoji, uppercase-tracked labels, or heavy shadows outside dialogs.

## 8. Never write N+1 queries

An **N+1** is any code path where one logical operation issues `1 + N` round-trips that scale with input size: a parent fetch (1) plus a per-child fetch (N). The same shape shows up in background tasks that poll a database row each iteration of a long loop. Treat these as bugs, not optimizations — fix them at write time.

### 8.1 Eager-load every relation you will read

Any relation accessed during response serialization or downstream logic MUST be eager-loaded in the same query that fetched the parent — via `joinedload(...)` or `contains_eager(...)` per §5.1 — paired with `load_only(...)` so the eager-load doesn't drag heavy blobs.

Never rely on lazy-load triggering during `_to_out(...)` / Pydantic serialization / template rendering. By the time SQLAlchemy emits the per-row SELECT, you've already lost.

### 8.2 Don't poll Postgres in long-running task loops

Background tasks (Celery jobs, batch processors) often need to react to external state — typically a cancel signal. Do NOT do this with `db.refresh(job, ["status"])` or any per-iteration `select(...)`. For a job processing N patients, that's N extra SELECTs each round-trip and per-tick TCP latency. It also keeps the row hot in the DB cache for no reason.

**Use Redis as the cancel/control signal.** The mutating route writes a flag; the worker polls Redis (already an open in-process connection in our pattern) each iteration.

Pattern (already in use for `merge:job:*` and `scrape:job:*`):

```python
# Helper, alongside _log_key / _stream_chan in the task module:
def _cancel_key(job_id: str) -> str:
    return f"<resource>:job:{job_id}:cancel"

# In the cancel route — write the flag with a generous TTL:
crud.mark_cancelled(db, obj)
redis_client().set(f"<resource>:job:{job_id}:cancel", "1", ex=86400)

# In the task loop — read the flag, never refresh the ORM:
cancel_key = _cancel_key(job_id)
for item in target_ids:
    try:
        if rc.get(cancel_key) == "1":
            cancelled = True
            break
    except Exception:
        pass
    ...
```

The one-shot status check at task start (before the loop, to honor a cancel that arrived while PENDING) and the recovery check inside the outer exception handler may stay as DB lookups — they fire at most twice per task lifetime, so they don't scale with input.

### 8.3 Batch when you need data for N ids

If you have a list of N IDs and need a column for each, write ONE query: `WHERE id IN (...)` or `WHERE id = ANY(:ids)`, build a `{id: row}` dict, then iterate in Python. Never `for id in ids: db.scalar(select(...).where(... == id))`.

### 8.4 Pipeline fan-out IO

Multiple Redis or HTTP calls inside a loop? Use `redis_client.pipeline()` for Redis (one round-trip), and `asyncio.gather` / a single multi-get for HTTP. Same principle: replace `1 + N` round-trips with `1`.

### 8.5 Rule of thumb

If a code path's query count grows with input size, and each query has the same shape, you have an N+1. Either:
1. Fold them into one batched query, OR
2. Move the per-iteration signal out of the database (Redis, in-memory state, etc.).

Code review should flag this on first read. Don't merge it.

## 9. Patient merge + form research

The merge (`backend/app/tasks/merge.py`) is **backend-deterministic**, not LLM-driven:

- **No LLM by default** (decided 2026-12-17): `MERGE_USE_LLM=false` runs the
  backend passes alone (`_postprocess`) — no `llm_config` is read, a merge job
  never fails for lack of one. `MERGE_USE_LLM=true` brings back the LLM step
  below (kept, not removed); everything after it is identical in both modes.
- **Numeric bounds per field** (`app/services/plausibility.py`, both modes): a
  source value outside its field's bounds (impossible, not merely abnormal —
  adult weight 2 kg) takes the ASIK value when ASIK's is in bounds, else
  `merged_value = null` so sync **never sends it to ASIK**. Flagged as
  `epus_implausible` with the bounds in `reasoning`, and listed (labels +
  bounds, no values) in `patients.implausible_fields` (JSONB, `none_as_null` —
  `None` must be SQL NULL) — the "Nilai di luar batas wajar" card on
  `/dashboard` and the banner on `/patients` (petugas: own puskesmas) read it
  via `GET /patients?implausible=true`. Bound labels must be ones the
  converter emits (pinned by `tests/test_merge_plausibility.py`); units that
  differ between sources (Trombosit, Berat Lahir) stay out. The CREATE step
  sends `simpus_to_asik` output without a merge, so it applies the same bounds
  itself (`clear_out_of_range`, test-pinned). A flagged field is **never
  default-filled** by sync (decided 2026-12-17): `_execute_sync(hold_fields=…)`
  → config `no_default_fields` → the runner's `_fill_required_defaults` skips
  it, so a form where it is REQUIRED is held back (`incomplete_data`) — e.g. a
  6 kg weight holds the whole Gizi form (BB, TB, lingkar perut) until SIMPUS is
  fixed. Every sync entry (manual, cron batch, CREATE) passes it (test-pinned).
  Such a patient is still stamped `asik_synced_at` (held forms count as
  skipped); recovery comes from the correction rule below.
- **Only two required questions may be default-filled** (decided 2026-12-22,
  after a sync sent kreatinin 0.9 / ureum 25 / e-LFG 95 / lingkar perut 80 that
  nobody measured): "Apakah Anda penyandang disabilitas?" → Non disabilitas and
  "Apakah Anda pernah dinyatakan tekanan darah tinggi?" → Tidak
  (`asik_defaults.ALLOWED_DEFAULT_LABELS`; the runner has no fallback of its
  own). Any other empty required question holds its form back
  (`incomplete_data`) — e.g. no lingkar perut in SIMPUS holds the Gizi form.
  Pinned by `tests/test_asik_defaults.py` and
  `scrapers/asik_sync/tests/test_no_default_fields.py`. Adding a question is a
  product decision, not a code change.
  **"Apakah Anda sedang hamil?" is answered by the converter, never held**
  (decided 2026-12-23): `simpus_to_asik._sedang_hamil` — `pemeriksaan.is_hamil`
  = 1, else a pregnancy ICD (Z33–Z36, O09, O10–O48) on the visit, else a
  posyandu ibu-hamil visit still under 42 weeks on the visit date → "Ya";
  otherwise "Tidak". The "Tidak" fallback is Zufar's decision, not a runner
  default — it is not a third entry in `ALLOWED_DEFAULT_LABELS`.
- **A corrected SIMPUS visit is re-merged and re-synced** (decided
  2026-12-17, `app/tasks/simpus.py`): `simpus_visits.content_hash` = HMAC of
  the visit's `simpus_to_asik` conversion — NOT the raw item, whose
  `update_at` / payment / PCare fields change on their own and would re-sync
  everyone. A pull that sees a new hash for a (NIK, day) clears `merged_at` +
  `asik_synced_at` on the paired **MATCHED** row (and `merged_at` on its
  cross-date twin; the merge's twin shortcut skips `merged_at IS NULL`), so the
  NORMAL merge and sync redo it. NULL hash (pre-0047 rows, failed conversion)
  is never a change. Never clear a non-MATCHED row's `asik_synced_at`: CREATE
  would register the patient in ASIK twice. Automatic only inside the cron
  **lookback** window (default 3 days); `pull_due` re-pulls 7 days, so an older
  correction is reset but waits for a backfill. A converter change alters every
  hash → one re-merge/re-sync of the pulled window.
  The reset misses a patient CREATE registered with a held form whose SIMPUS
  value is fixed before the row turns MATCHED (the cron pulls SIMPUS before it
  reads ASIK). So the merge also clears `asik_synced_at` whenever a field in the
  old `implausible_fields` is no longer flagged (`_released_hold`, test-pinned).
- With the LLM on, the LLM is given `(converted-source, raw ASIK)` and emits items **only for both-filled
  fields it must judge for conflict**. Patient identity is **withheld from the LLM**:
  `_strip_identitas_for_llm` trims `identitas_pasien` to `Jenis Kelamin` / `Tanggal Lahir`
  / `Tempat Lahir` (age/sex context for the plausibility check) and the raw ASIK
  `detail_data` block is dropped from the prompt — the backend still consumes the full
  `converted` / `asik`. The backend owns field **presence + raw values + status** via
  `_complete_source_fields` / `_rebuild_identitas` / `_normalize_status_flags`
  (it adds every one-sided/empty source field, overwrites values from source, **prunes
  anything not in a source** → zero hallucination).
- **Clinical fields: source (ePuskesmas) wins** every conflict; ASIK fills gaps.
  **Identitas is the INVERSE — ASIK-wins**: `_rebuild_identitas` builds identity from
  source + ASIK `detail_data`, taking the ASIK value when present and using ePuskesmas
  only to fill gaps (ASIK is the system of record for identity). Rendered first on the
  detail page.
- Consequence: field presence/values/status are **model-independent** (all models produce
  byte-identical merges). So **merge data quality ≈ converter quality**, not prompt/model.
  The quality bottleneck is `app/services/<source>_to_asik.py`.

**Do NOT hand-roll converter audits / coverage / drift / hallucination checks.** Use the
**`ckg-form-research` skill** (`.claude/skills/ckg-form-research/`) — it's the canonical,
generalized (`--source X`) tooling for: adding a data source, auditing/extending a
`<source>_to_asik` converter, detecting ASIK drift, and verifying merge quality. Start at
its `RESEARCH_STATUS.md` (`.claude/skills/ckg-form-research/RESEARCH_STATUS.md`).

When you change a converter or anything under `backend/app/`: **restart the Celery worker**
and **re-merge** affected patients with `force_remerge` (see project memory).

## 10. Scope: SIMPUS → ASIK single entry (what was removed, and why)

Since 2026-12-14 this app has one job: puskesmas staff enter a CKG visit **once,
in SIMPUS**, and ckg-ai fills ASIK from it (cron: SIMPUS pull → ASIK scrape →
merge → sync → create). ePuskesmas code stays only as a reference.

Removed in that refocus — do not reintroduce without an explicit decision:
the disease registries / Kertas Kerja (hipertensi, DM, dislipidemia, obesitas,
bayi kuning), the GD Puasa report, the HT/DM dashboards, the explainer chatbot
(`chatbot/`), the loop agent (`loop-agent/`), CKG Sekolah (`asik_sekolah`), the
visit summary and the mapping-reference page. Their DB tables / columns were
deliberately left in place (dropping them destroys data); the code no longer
reads them.

Read-only roles (Petugas Puskesmas / Pemantau, §7.15) see only: patient
monitoring, Analisis Konflik (conflicts), and sync progress. The internal admin sees
everything. Exceptions: petugas may set / clear (write-only) their own
puskesmas' ASIK credential, guarded by the ASIK login breaker, manage their
own puskesmas' daily schedule in plain language, and set its default ASIK
domicile for new patients; the one ASIK action they may trigger is the
rate-limited, login-only credential check (§7.15).

**Why a "Hanya SIMPUS" patient was not registered** (decided 2026-12-17) is
computed **on read**, no column: `PatientOut.asik_status` / `asik_status_alasan`
from `app/services/create_skip_reason.py`, inside the list / detail query's one
SELECT (LEFT JOIN cron_configs + puskesmas prerequisites, two CASE-wrapped
subqueries). `create_batch` imports the same SQL expressions and own-NIK / age
gate from there, and shared sentences are the `sync_failure_reason` constants —
`tests/test_create_skip_reason.py` pins that the rows the CREATE step attempts
are exactly the rows labelled `menunggu_jadwal`. A new CREATE gate goes in that
module, never inline in `create_batch`.

**A register answer that retrying cannot change is not retried** (decided
2026-12-22): `already_served` ("Individu sudah menerima layanan", CKG is once a
year) and `dukcapil_invalid` are stored in `patients.asik_create_block`
(`CREATE_BLOCK_OUTCOMES`); `create_batch` skips the row while it is set, the
list shows `sudah_menerima_layanan` / `ditolak_dukcapil`. A SIMPUS pull whose
`content_hash` for that (NIK, day) changed clears it (`_release_create_block`
in `app/tasks/simpus.py`, same hash rule as the re-sync in §9) → one more try.
Transient errors (`error`, a failed click) stay retried. Without this, the cron
lookback re-registered the same patients every run (~80 s each, a failed job
each — 17 of 32 BONANG I patients on 2026-12-22).

**Ask ASIK before opening the form** (decided 2026-12-23): `create_batch` first
sends every candidate's step-1 identity to ASIK's `register-pre` (the
"Selanjutnya" validation, read-only — nothing is stored until `register-ckg`)
in ONE runner (`register.py` config `precheck`, ~0.2 s each). `ALREADY_SCREENED`
→ `already_served`, `INVALID_DATA` → `dukcapil_invalid`, settled without the
~84 s form (69 % of BONANG I's attempts that day); `VALID`, any other code or no
answer → the normal register flow, so a failed precheck never skips anyone.
For `already_served` ASIK's `alert_detail` (health centre, screening date,
service — never the name it echoes) goes to `patients.asik_create_block_detail`
and into the petugas' reason ("…: CKG Umum di BONANG I pada 10/08/2026");
cleared with the block. Pinned by `tests/test_create_precheck.py` and
`scrapers/asik_sync/tests/test_precheck.py`.

**A visit missing what ASIK's registration requires is held, never defaulted**
(decided 2026-12-28): `create_skip_reason.simpus_data_kurang` — no address
(`pasien.alamat` / dusun / RT-RW all empty: "Daftarkan" stays disabled; 69
DEMAK I patients were retried every night, ~50 min/night, 2026-12-23..27) or
no recognised `pasien.status` (was sent as "Belum Menikah"). The SIMPUS pull
(`simpus._mark_simpus_data_gaps`, after `_release_create_block`) sets
`asik_create_block = simpus_data_kurang` with `{"kurang": [...]}` and clears it
once a pull sees the visit complete; it never overwrites a register answer.
The list shows `data_simpus_kurang` naming the fields; `create_one_patient`
refuses such a visit too (manual route). Pinned by `tests/test_simpus_correction.py`,
`tests/test_create_skip_reason.py`, `tests/test_create_precheck.py`.

**A Nakes form we have data for is never silently dropped** (decided
2026-12-31): on an exam the batch itself just started (create flow), ASIK
sometimes loses every Nakes row — or its Input Data button — after the first
submit until the page is loaded again. The runner reloads the detail page
(`_row_after_reload`, at most `_MAX_DETAIL_RELOADS` per patient) before
recording `row_vanished` / `no_button`, and both count as **failed**
(`FORM_FAILED` in `app/tasks/sync.py`), so the patient is retried. `no_button`
used to count as skipped and stamped 4 patients with unsent Nakes forms.
`tests/test_sync_form_status.py` pins that every runner status counts exactly once.

**ASIK allows one session per account** (measured 2026-12-22): a dead session
still renders the page for ~1 s, then gets 401s and logs itself out to
`/auth/login`. `register.py` therefore never trusts a visible "Daftar Baru"
without `GET /me` == 200 (`_wait_registration_page`); a session that ended
**before anything was typed** gets one fresh login + retry, later never (the
form may hold the patient). The error text starts with `SESSION_ENDED_MSG`,
mapped for petugas by `sync_failure_reason.SESSION_ENDED_MARKER` (test-pinned).
Petugas are told on Jadwal Otomatis / Kredensial ASIK to pick a time outside
service hours — their own ASIK login and CKG Bot's end each other's session.

---

## 11. One frontend (frontend-dashboard and frontend-shared were removed)

Since 2026-12-15 there is **one** frontend app: `frontend-internal/` (a Vite +
React Router SPA; Next.js until the same day), serving all
three roles (§7.15). `frontend-dashboard/` (the client app) and `frontend-shared/`
(synced into each app as `_shared/` via `sync-shared`, imported as `@shared/*`)
are gone. What they shared now lives in `frontend-internal/features/patients/`
and `frontend-internal/features/sync/`, imported as `@/features/...`. Deploy
builds one frontend image; the `frontend-dashboard` compose service is gone.

- **Do not reintroduce a second app** or any sync/copy/symlink mechanism
  between frontends. One screen, one file.
- **Role differences are handled by `canOpen` / `useCanManage`** (§7.15), not
  by forking a page or component per role. If a role needs a different view,
  branch inside the one component or inject a slot; never copy it.

Why: the two-app split drifted — the client app and the admin app showed
different numbers for the same metric, and nobody noticed until a client asked.
The whole `frontend-shared/` + sync machinery existed only to fight that drift.
One app removes the problem instead of policing it.

## 12. Don't let a bug survive the push

`master` deploys to a live clinical app. These are the cheap checks that catch
the failures we have actually shipped — run them before you say a change is
done, not after review.

### 12.1 Verify what you changed, in the layer you changed it

| You touched | You must run |
|---|---|
| `frontend-internal/**` | `pnpm typecheck` + `pnpm lint` + `pnpm build`; for role-related changes (routes, gating, auth), log in as **each of the three roles** in a browser |
| `frontend-internal/Dockerfile`, `nginx/`, base path | build the image and curl `<base>`, a deep link (`<base>/patients/x`), `<base>/sso` and an asset from `index.html`: all 200 with the CSP header, a missing `<base>/assets/…` must be 404 |
| `backend/app/**` | `pytest` for the affected area + **restart the Celery worker** |
| backend auth / RBAC / a new endpoint | the above, and `tests/test_security_hardening.py` must stay green (prod/user surface allowlists, §7.15); SIMPUS SSO changes also `tests/test_simpus_sso.py` |
| a `<source>_to_asik` converter | the `ckg-form-research` tooling + re-merge with `force_remerge` (§9) |

"It typechecks" is not "it works". Typecheck and lint prove the code compiles —
they say nothing about what renders. For a visible change, say plainly in your
report **whether you looked at it in a browser or not**; an unverified claim that
something renders correctly is worse than an honest "not verified visually".

### 12.2 Report honestly

State what you ran and what it said. If a check failed, say so with the output.
If you skipped one, say which and why. Never describe a change as verified on
the strength of a check you did not run.

### 12.3 A guard you add must be a guard that can't be dropped

When you extend a drift guard, wire it **all the way**. A guard that a later
edit can silently remove with no test failing (e.g. an allowlist entry that no
test asserts) looks present and isn't. Same principle everywhere: a check nothing
enforces is documentation, not a check.

### 12.4 Logs are for tracing a petugas' problem — ids only

The API process logs through `app/core/logging_config.py` (called in
`app/main.py`; without it every `app.*` INFO line was dropped — found on the
first demakkab deploy, 2026-12-21). Celery formats its own. Read them with
`docker compose logs backend|celery_worker`.

- Log the **ids** that let you find the rows: puskesmas UUID + SIMPUS
  `id_puskesmas`, user UUID / `simpus_user`, cron run / job id, target date,
  step. **Never** NIK, patient or staff names, credentials, JWT / launch / pull
  tokens, or raw SIMPUS / ASIK payloads. (Older `create_patient.py` lines still
  print NIK; don't copy that.)
- SSE URLs carry `?token=`: the uvicorn access log is redacted by a filter
  (`tests/test_logging_config.py`). Never log a full request URL yourself.
- Cron run state changes log in `crud/cron_run.py` (one place), not at each
  call site. No extra query just to enrich a log line (§5, §8).
- Container logs vanish when a container is recreated (every deploy).

### 12.5 A deploy drains the worker, it does not cut a batch

(decided 2026-12-23) Stopping `celery_worker` (SIGTERM: `docker compose stop` /
`up -d` recreate) sets a Redis flag (`app/core/worker_drain.py`, set in the
`worker_shutting_down` handler, cleared by the next worker's `worker_ready`).
The cron SYNC and CREATE batches check it **before each patient**: they finish
the patients in progress, then `Task.replace` themselves with a task for the
rest — same `link` / `link_error`, so the run advances only after its last
patient, and the resumed task does not re-stamp `sync_total`. Celery waits for
them; compose gives it `stop_grace_period: 15m`. Pinned by
`tests/test_worker_drain.py`.

- Only those two drain. A scrape / merge / single sync / manual create batch
  still runs to the end within the grace period or is killed at 15 min.
- A killed task's message only comes back after the broker's 24 h
  `visibility_timeout`, and its cron run stays `running` (blocking that
  puskesmas' next schedule) — so never `docker kill`, `stop -t <short>` or
  shorten the grace period to speed a deploy up.
- A new long-running per-patient loop must check `worker_drain.is_draining`
  the same way, or it is cut mid-patient on every deploy.

## 13. Production is not a scratchpad

The prod server (`simpus-app-prd`) runs the live app on **finite disk**. It has
already been taken down by a maintenance command that was "just a read": a
**dump of the prod database written onto the prod VPS filled the disk and caused
an outage**. Postgres cannot write to a full disk, so the app dies — and the
dump that caused it is the thing you have to delete to recover.

**Never write bulk data onto the prod VPS.** No `pg_dump`, no `docker cp` of a
volume, no CSV/JSON export of a table, no log tarball, no `tar` of anything —
not to `~`, not to `/tmp`, not "just for a minute". Size on disk is not
proportional to how quick the command felt.

If you genuinely need prod data:

1. **Ask Zufar first.** Say what you need, why, and how large it will be.
2. Prefer **not copying it at all** — answer the question with a `psql` query
   that returns counts/aggregates (`docker exec ckg-ai-postgres-1 psql -U ckg_ai
   -d ckg_ai -c "SELECT count(*) …"`). Almost every "I need a dump" is really a
   question a `SELECT count(*)` answers.
3. If a dump is truly required: `df -h /` **first**, confirm free space is
   several times the expected size, stream it **off-box** rather than landing it
   on prod, and delete it in the same session — named explicitly, per the global
   delete rules.

Also on prod, per `.claude/skills/ckg-deploy/SKILL.md`:

- **Never touch `postgres` or `redis`** — no `build`, `stop`, `rm`, `restart`,
  `down`, or recreate. After any deploy, confirm `postgres` uptime is
  **unchanged** as proof.
- **Never `docker ... prune`** or any bulk/`--all` cleanup, including when disk
  is full. A full disk is a **stop-and-ask**, not a self-authorized cleanup.
- **Never delete or modify existing `.env` values**; only add missing keys.
- **Never silently kill in-flight work** (scrape / merge / warm / cron) — the
  preflight inventories it; confirm kill-vs-resume with Zufar.

Report a disk problem. Do not fix it by deleting things.

## 14. Destructive commands, and who owns the history

These are not style preferences. Each one has already cost real work — locally
and on the server. They apply on **any** machine, to **any** agent working here.

### 14.1 Never delete what you did not create

Only ever delete, remove, or stop a resource **you created in this session**,
named **explicitly**. Never a broad, machine-wide, or "unused" sweep.

- **No `prune`, ever** — `docker system/container/image/volume/network/builder
  prune`. A machine-wide `docker container prune` once wiped every stopped
  container on a dev machine. **Stopped ≠ garbage**: containers are kept
  deliberately, to be started on demand.
- No `docker rm` / `rmi` / `volume rm` / `network rm` on anything you did not
  create this session. No `docker compose down -v` or `--remove-orphans`.
- No `rm -rf`, bulk delete, `git clean`, or `git reset --hard` over files you
  did not create this session.

**Before any delete: list what it will affect** (`docker ps -a`, `ls`) and
confirm every item is yours. If you cannot *prove* an item is yours, leave it.
If a problem seems to call for cleanup (disk full, port taken), **stop and ask** —
describe the situation and propose the minimal, named fix. Do not self-authorize.

### 14.2 Clean up what you *did* start

- Long-running processes you started (`pnpm dev` / vite, watchers, tunnels, Playwright
  or agent-browser sessions) — kill them before you finish. If one must stay up,
  say so explicitly with its PID and port. Never orphan a dev server. Only kill
  processes **you** started.
- Debug/one-off scripts — do not leave them in the repo or on the server. If one
  is genuinely worth keeping, say so explicitly and get a decision.

### 14.3 Zufar owns the branches and the history

- **Never create a branch** — not "to be safe", not a backup branch. Work on the
  checked-out branch. If you think a new branch is needed, ask, and say which
  parent you would use.
- **Never commit or push unless explicitly told to.** Finish the work, leave the
  tree dirty, and report what changed. Do not `git add`. Do not offer a
  "checkpoint commit" and then make it — offer, and wait.
- **Never rewrite history on your own** — no `reset --hard`, `rebase`,
  `commit --amend`, or force-push. When a reset *is* asked for, check the
  topology first (`git log --oneline <parent>..HEAD`, check for an upstream) and
  prove afterwards that nothing was lost.

### 14.4 "Check" / "review" / "investigate" means report, then stop

If the request is to look into something, **the findings are the deliverable** —
not a diff. Do not fix, refactor, commit, or deploy off the back of it, however
small or certain the fix. Report, propose, wait for an explicit go. Certainty is
not authorization; if you cannot tell whether a report or an implementation is
wanted, ask. One question is cheap; a wrong large diff burns review time, which
is the scarce resource here.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.
